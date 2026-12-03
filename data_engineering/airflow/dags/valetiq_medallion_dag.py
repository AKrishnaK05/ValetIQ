"""Schedule finite warehouse publications against the continuous streaming store."""
from datetime import timedelta

import pendulum
from airflow import DAG
from airflow.models.param import Param
from airflow.operators.bash import BashOperator

with DAG(
    dag_id="valetiq_medallion_pipeline",
    description="Reconcile canonical Silver and publish validated PostgreSQL analytics",
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    schedule="*/15 * * * *",
    catchup=False,
    max_active_runs=1,
    params={"backfill": Param(False, type="boolean")},
    default_args={"owner": "valetiq-data-eng", "retries": 2, "retry_delay": timedelta(minutes=2)},
    tags=["valetiq", "warehouse"],
) as dag:
    BashOperator(
        task_id="validate_and_publish",
        bash_command=(
            "python -m data_engineering.warehouse.publish"
            "{% if params.backfill %} --backfill{% endif %}"
        ),
        execution_timeout=timedelta(minutes=12),
        do_xcom_push=False,
    )
