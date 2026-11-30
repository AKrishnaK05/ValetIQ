"""
Apache Airflow DAG: ValetIQ Medallion Lakehouse, Warehouse & ML Orchestration.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.bash import BashOperator

default_args = {
    "owner": "valetiq-data-eng",
    "depends_on_past": False,
    "email_on_failure": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=3),
}

with DAG(
    dag_id="valetiq_medallion_pipeline",
    description="Orchestrates Bronze -> Silver -> Gold Star Schema Warehouse -> DQ Gate -> ML Training",
    default_args=default_args,
    start_date=datetime(2026, 1, 1),
    schedule_interval="0 2 * * *",
    catchup=False,
    tags=["valetiq", "lakehouse", "spark"],
) as dag:
    bronze_task = BashOperator(
        task_id="bronze_ingest",
        bash_command="python /opt/airflow/data_engineering/pipelines/bronze_ingest.py",
    )

    silver_task = BashOperator(
        task_id="silver_transform_dedup",
        bash_command="python /opt/airflow/data_engineering/pipelines/silver_transform.py",
    )

    gold_task = BashOperator(
        task_id="gold_star_schema_warehouse",
        bash_command="python /opt/airflow/data_engineering/pipelines/gold_warehouse.py",
    )

    dq_task = BashOperator(
        task_id="data_quality_gate",
        bash_command="python /opt/airflow/data_engineering/pipelines/data_quality.py",
    )

    bronze_task >> silver_task >> gold_task >> dq_task
