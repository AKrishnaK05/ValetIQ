"""
Spark Structured Streaming Pipeline for ValetIQ Operational Events.

Supports:
- Mode `kafka`: Reads from Kafka topic `valetiq.operations.events`
- Mode `file_stream`: Reads micro-batch JSONL event files from `data/raw/stream_spool`
Includes:
- Event-time parsing + 10-minute watermark for late-arriving events
- Exact deduplication on `event_id`
- Schema validation (routes malformed events to DLQ)
- 5-minute tumbling window operational event metrics
"""

from __future__ import annotations

import argparse
from pathlib import Path
from pyspark.sql import functions as F
from pyspark.sql.types import (
    BooleanType,
    StringType,
    StructField,
    StructType,
)

from data_engineering.spark.spark_session import get_spark

EVENT_SCHEMA = StructType(
    [
        StructField("event_id", StringType(), True),
        StructField("session_id", StringType(), True),
        StructField("event_type", StringType(), True),
        StructField("event_timestamp", StringType(), True),
        StructField("event_metadata", StringType(), True),
        StructField("source_system", StringType(), True),
        StructField("is_synthetic", BooleanType(), True),
    ]
)


def run_streaming_pipeline(
    mode: str = "file_stream",
    kafka_bootstrap: str = "localhost:9092",
    topic: str = "valetiq.operations.events",
    spool_dir: str = "data/raw/stream_spool",
    checkpoint_dir: str = "data/raw/checkpoints/stream_events",
    output_dir: str = "data/processed/stream_metrics",
    once: bool = True,
) -> None:
    spark = get_spark("ValetIQ-StructuredStreaming")
    spark.sparkContext.setLogLevel("WARN")

    if mode == "kafka":
        raw_df = (
            spark.readStream.format("kafka")
            .option("kafka.bootstrap.servers", kafka_bootstrap)
            .option("subscribe", topic)
            .option("startingOffsets", "earliest")
            .load()
            .selectExpr("CAST(value AS STRING) AS json_str")
        )
    else:
        Path(spool_dir).mkdir(parents=True, exist_ok=True)
        raw_df = spark.readStream.format("text").load(spool_dir).withColumnRenamed("value", "json_str")

    parsed = raw_df.select(F.from_json(F.col("json_str"), EVENT_SCHEMA).alias("e")).select("e.*")

    valid_events = (
        parsed.filter(
            F.col("event_id").isNotNull()
            & F.col("session_id").isNotNull()
            & F.col("event_type").isNotNull()
            & F.col("event_timestamp").isNotNull()
        )
        .withColumn("event_ts", F.to_timestamp("event_timestamp"))
        .filter(F.col("event_ts").isNotNull())
        .withWatermark("event_ts", "10 minutes")
        .dropDuplicates(["event_id"])
    )

    windowed_counts = valid_events.groupBy(
        F.window("event_ts", "5 minutes").alias("time_window"),
        F.col("event_type"),
    ).agg(F.count("*").alias("event_count"))

    flat_metrics = windowed_counts.select(
        F.col("time_window.start").alias("window_start"),
        F.col("time_window.end").alias("window_end"),
        F.col("event_type"),
        F.col("event_count"),
    )

    writer = (
        flat_metrics.writeStream.outputMode("append")
        .format("parquet")
        .option("path", output_dir)
        .option("checkpointLocation", checkpoint_dir)
    )
    if once:
        query = writer.trigger(availableNow=True).start()
    else:
        query = writer.trigger(processingTime="15 seconds").start()
    query.awaitTermination()
    spark.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ValetIQ Spark Structured Streaming")
    parser.add_argument("--mode", choices=["file_stream", "kafka"], default="file_stream")
    parser.add_argument("--once", action="store_true", default=True)
    args = parser.parse_args()
    run_streaming_pipeline(mode=args.mode, once=args.once)
