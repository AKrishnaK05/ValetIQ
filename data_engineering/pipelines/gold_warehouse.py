"""
Gold Layer & Star Schema Dimensional Warehouse Builder (PySpark).

Builds:
1. Dimensional Model (`data/warehouse/`):
   - Dimensions: dim_customer, dim_vehicle, dim_business, dim_parking_facility, dim_valet, dim_date, dim_time
   - Facts: fact_valet_sessions, fact_parking_assignments, fact_retrievals, fact_reviews, fact_payments
2. Gold Analytical & ML Feature Datasets (`data/warehouse/gold_*`):
   - gold_business_daily_kpis (for Power BI & Admin Historical Analytics)
   - gold_hourly_demand (for ML Model 1: Demand Forecasting)
   - gold_retrieval_features (for ML Model 2: Retrieval-Time Prediction)
   - gold_departure_features (for ML Model 3: Customer Departure Prediction)
"""

from __future__ import annotations

from pathlib import Path
from pyspark.sql import functions as F
from pyspark.sql.window import Window

from data_engineering.spark.spark_session import get_spark


def run_gold_warehouse(
    silver_dir: str = "data/processed/silver",
    warehouse_dir: str = "data/warehouse",
) -> dict[str, int]:
    spark = get_spark("ValetIQ-GoldWarehouse")
    spark.sparkContext.setLogLevel("WARN")

    s_root = Path(silver_dir)
    w_root = Path(warehouse_dir)
    w_root.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}

    businesses = spark.read.parquet(str(s_root / "businesses"))
    facilities = spark.read.parquet(str(s_root / "parking_facilities"))
    links = spark.read.parquet(str(s_root / "business_facility_links"))
    spaces = spark.read.parquet(str(s_root / "parking_spaces"))
    valets = spark.read.parquet(str(s_root / "valet_staff"))
    customers = spark.read.parquet(str(s_root / "customers"))
    vehicles = spark.read.parquet(str(s_root / "vehicles"))
    weather = spark.read.parquet(str(s_root / "weather_daily"))
    sessions = spark.read.parquet(str(s_root / "valet_sessions"))
    p_assign = spark.read.parquet(str(s_root / "parking_assignments"))
    v_assign = spark.read.parquet(str(s_root / "valet_assignments"))
    payments = spark.read.parquet(str(s_root / "payments"))
    reviews = spark.read.parquet(str(s_root / "reviews"))

    # 1. Dimensions
    dim_business = businesses.select(
        "business_id", "business_code", "business_name", "business_type", "location", "latitude", "longitude"
    )
    dim_facility = facilities.select(
        "facility_id", "facility_name", "location", "latitude", "longitude", "capacity", "parking_cost", "facility_status"
    )
    dim_valet = valets.select("valet_id", "business_id", "employee_name", "joining_date", "experience_level", "shift_type")
    dim_customer = customers.select("customer_id", "customer_name", "customer_type", "customer_segment", "registration_date")
    dim_vehicle = vehicles.select("vehicle_id", "customer_id", "registration_number", "vehicle_model", "vehicle_type", "vehicle_size", "fuel_type")

    dim_date = (
        weather.select(F.col("weather_date").alias("date_key"), "weather_condition", "temp_c", "precipitation_mm", "traffic_congestion_index")
        .withColumn("year", F.year("date_key"))
        .withColumn("month", F.month("date_key"))
        .withColumn("day_of_week", F.dayofweek("date_key"))
        .withColumn("is_weekend", F.dayofweek("date_key").isin(1, 7))
    )
    dim_time = spark.range(0, 24).select(
        F.col("id").cast("int").alias("hour_key"),
        F.when(F.col("id").between(6, 11), "MORNING")
        .when(F.col("id").between(12, 16), "AFTERNOON")
        .when(F.col("id").between(17, 21), "EVENING")
        .otherwise("NIGHT")
        .alias("day_period"),
        F.col("id").isin(12, 13, 14, 19, 20, 21, 22).alias("is_peak_hour"),
    )

    dims = {
        "dim_business": dim_business,
        "dim_parking_facility": dim_facility,
        "dim_valet": dim_valet,
        "dim_customer": dim_customer,
        "dim_vehicle": dim_vehicle,
        "dim_date": dim_date,
        "dim_time": dim_time,
    }
    for name, df in dims.items():
        df.write.mode("overwrite").parquet(str(w_root / name))
        counts[name] = df.count()

    # 2. Star Schema Fact Tables
    fact_sessions = sessions.select(
        "session_id",
        "ticket_code",
        "business_id",
        "customer_id",
        "vehicle_id",
        F.col("request_date").alias("date_key"),
        F.col("request_hour").alias("hour_key"),
        "session_status",
        "request_timestamp",
        "parking_timestamp",
        "retrieval_request_timestamp",
        "handover_timestamp",
        F.col("total_parking_duration").cast("double").alias("total_parking_duration_sec"),
        F.col("total_retrieval_time").cast("double").alias("total_retrieval_time_sec"),
        "weather_condition",
        "is_peak_hour",
    )

    fact_parking_assignments = p_assign.join(
        sessions.select("session_id", "business_id", "vehicle_id", F.col("request_date").alias("date_key")),
        on="session_id",
        how="inner",
    ).select(
        "assignment_id",
        "session_id",
        "business_id",
        "facility_id",
        "space_id",
        "vehicle_id",
        "date_key",
        "allocation_method",
        "assigned_at",
        "parking_confirmed_at",
        "released_at",
    )

    ret_va = v_assign.filter(F.col("assignment_type") == "RETRIEVAL")
    fact_retrievals = (
        ret_va.join(
            sessions.select(
                "session_id",
                "business_id",
                F.col("request_date").alias("date_key"),
                F.hour("retrieval_request_timestamp").alias("retrieval_hour"),
                "retrieval_request_timestamp",
                "total_retrieval_time",
                "weather_condition",
            ),
            on="session_id",
            how="inner",
        )
        .join(p_assign.select("session_id", "facility_id", "space_id"), on="session_id", how="left")
        .select(
            F.col("assignment_id").alias("retrieval_assignment_id"),
            "session_id",
            "business_id",
            "facility_id",
            "valet_id",
            "date_key",
            "retrieval_hour",
            "retrieval_request_timestamp",
            "started_at",
            "completed_at",
            F.col("estimated_duration").cast("double").alias("estimated_duration_sec"),
            F.col("actual_duration").cast("double").alias("actual_fetch_sec"),
            F.col("total_retrieval_time").cast("double").alias("total_retrieval_time_sec"),
            "weather_condition",
        )
    )

    fact_reviews = reviews.select(
        "review_id",
        "session_id",
        "customer_id",
        "business_id",
        F.to_date("review_timestamp").alias("date_key"),
        "overall_rating",
        "waiting_time_rating",
        "staff_behavior_rating",
        "vehicle_handling_rating",
        "communication_rating",
        "sentiment_label",
        "written_feedback",
        "review_timestamp",
    )

    fact_payments = payments.join(
        sessions.select("session_id", "business_id", F.col("request_date").alias("date_key")),
        on="session_id",
        how="inner",
    ).select("payment_id", "session_id", "business_id", "date_key", "amount", "currency", "payment_method", "payment_status", "paid_at")

    facts = {
        "fact_valet_sessions": fact_sessions,
        "fact_parking_assignments": fact_parking_assignments,
        "fact_retrievals": fact_retrievals,
        "fact_reviews": fact_reviews,
        "fact_payments": fact_payments,
    }
    for name, df in facts.items():
        df.write.mode("overwrite").parquet(str(w_root / name))
        counts[name] = df.count()

    # 3. Gold Business Daily KPIs
    daily_sess = fact_sessions.groupBy("business_id", "date_key").agg(
        F.count("*").alias("total_requests"),
        F.sum(F.when(F.col("session_status") == "COMPLETED", 1).otherwise(0)).alias("completed_sessions"),
        F.round(F.avg("total_parking_duration_sec") / 60.0, 2).alias("avg_parking_minutes"),
        F.round(F.avg("total_retrieval_time_sec") / 60.0, 2).alias("avg_retrieval_minutes"),
    )
    daily_rev = fact_reviews.groupBy("business_id", "date_key").agg(
        F.count("*").alias("review_count"),
        F.round(F.avg("overall_rating"), 2).alias("avg_overall_rating"),
        F.round(F.avg("waiting_time_rating"), 2).alias("avg_wait_rating"),
    )
    daily_pay = fact_payments.groupBy("business_id", "date_key").agg(
        F.round(F.sum("amount"), 2).alias("total_revenue")
    )
    gold_daily = (
        daily_sess.join(dim_business.select("business_id", "business_name", "business_type"), on="business_id", how="left")
        .join(daily_rev, on=["business_id", "date_key"], how="left")
        .join(daily_pay, on=["business_id", "date_key"], how="left")
        .fillna({"review_count": 0, "total_revenue": 0.0})
    )
    gold_daily.write.mode("overwrite").parquet(str(w_root / "gold_business_daily_kpis"))
    counts["gold_business_daily_kpis"] = gold_daily.count()

    # 4. Gold ML Dataset 1: Hourly Demand Forecasting (complete business x date x hour grid)
    hourly_counts = (
        fact_sessions.groupBy("business_id", "date_key", "hour_key")
        .agg(F.count("*").alias("arrivals_count"))
    )
    biz_grid = dim_business.select("business_id", "business_type").crossJoin(
        dim_date.select("date_key", "day_of_week", "is_weekend", "weather_condition", "temp_c", "precipitation_mm", "traffic_congestion_index")
    ).crossJoin(dim_time.select("hour_key"))

    gold_demand = (
        biz_grid.join(hourly_counts, on=["business_id", "date_key", "hour_key"], how="left")
        .fillna({"arrivals_count": 0})
        .withColumn("hour", F.col("hour_key"))
        .withColumn("is_weekend", F.col("is_weekend").cast("int"))
    )
    w_lag = Window.partitionBy("business_id").orderBy("date_key", "hour_key")
    gold_demand = (
        gold_demand.withColumn("lag_1h", F.coalesce(F.lag("arrivals_count", 1).over(w_lag), F.lit(0)))
        .withColumn("lag_24h", F.coalesce(F.lag("arrivals_count", 24).over(w_lag), F.lit(0)))
        .withColumn("lag_168h", F.coalesce(F.lag("arrivals_count", 168).over(w_lag), F.lit(0)))
        .withColumn("target_next_30m_approx", (F.col("arrivals_count") * 0.5))
        .withColumn("target_next_60m", F.coalesce(F.lead("arrivals_count", 1).over(w_lag), F.lit(0)))
        .withColumn("target_next_120m", F.coalesce(F.lead("arrivals_count", 1).over(w_lag), F.lit(0)) + F.coalesce(F.lead("arrivals_count", 2).over(w_lag), F.lit(0)))
    )
    gold_demand.write.mode("overwrite").parquet(str(w_root / "gold_hourly_demand"))
    counts["gold_hourly_demand"] = gold_demand.count()

    # 5. Gold ML Dataset 2: Retrieval-Time Prediction Features
    biz_valet_cnt = valets.groupBy("business_id").agg(F.count("*").alias("total_valets"))
    w_ret = Window.partitionBy("business_id").orderBy(F.col("retrieval_request_timestamp").cast("long")).rangeBetween(-600, 0)
    gold_retrieval = (
        fact_retrievals.join(links.select("business_id", "facility_id", "distance_meters", "walking_time_sec", "driving_time_sec"), on=["business_id", "facility_id"], how="left")
        .join(dim_valet.select("valet_id", "experience_level"), on="valet_id", how="left")
        .join(dim_business.select("business_id", "business_type"), on="business_id", how="left")
        .join(biz_valet_cnt, on="business_id", how="left")
        .join(dim_date.select("date_key", "traffic_congestion_index", "temp_c", "precipitation_mm", "is_weekend"), on="date_key", how="left")
        .withColumn("concurrent_retrievals_10m", F.count("*").over(w_ret) - 1)
        .withColumn("retrieval_duration_min", F.round(F.col("total_retrieval_time_sec") / 60.0, 2))
    )
    gold_retrieval.write.mode("overwrite").parquet(str(w_root / "gold_retrieval_features"))
    counts["gold_retrieval_features"] = gold_retrieval.count()

    # 6. Gold ML Dataset 3: Customer Departure Prediction (parked session survival checkpoints)
    completed = (
        fact_sessions.filter((F.col("session_status") == "COMPLETED") & F.col("parking_timestamp").isNotNull() & F.col("retrieval_request_timestamp").isNotNull())
        .join(dim_business.select("business_id", "business_type"), on="business_id", how="left")
        .join(dim_customer.select("customer_id", "customer_type"), on="customer_id", how="left")
        .withColumn("actual_stay_min", (F.col("retrieval_request_timestamp").cast("long") - F.col("parking_timestamp").cast("long")) / 60.0)
        .withColumn("arrival_hour", F.hour("parking_timestamp"))
        .withColumn("day_of_week", F.dayofweek("date_key"))
    )
    # Create multiple elapsed checkpoints (30, 60, 120, 240 min) where vehicle is still parked
    checkpoints = spark.createDataFrame([(30,), (60,), (120,), (240,)], ["elapsed_min"])
    gold_departure = (
        completed.crossJoin(checkpoints)
        .filter(F.col("actual_stay_min") > F.col("elapsed_min"))
        .withColumn("remaining_min", F.col("actual_stay_min") - F.col("elapsed_min"))
        .withColumn("depart_within_15m", (F.col("remaining_min") <= 15.0).cast("int"))
        .withColumn("depart_within_30m", (F.col("remaining_min") <= 30.0).cast("int"))
        .withColumn("depart_within_60m", (F.col("remaining_min") <= 60.0).cast("int"))
        .select(
            "session_id",
            "business_id",
            "business_type",
            "customer_type",
            "date_key",
            "arrival_hour",
            "day_of_week",
            "elapsed_min",
            "depart_within_15m",
            "depart_within_30m",
            "depart_within_60m",
        )
    )
    gold_departure.write.mode("overwrite").parquet(str(w_root / "gold_departure_features"))
    counts["gold_departure_features"] = gold_departure.count()

    spark.stop()
    return counts


if __name__ == "__main__":
    run_gold_warehouse()
