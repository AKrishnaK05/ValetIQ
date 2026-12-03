FROM apache/airflow:2.9.2-python3.11
RUN pip install --no-cache-dir --timeout 120 "apache-airflow==2.9.2" "psycopg[binary]==3.2.6"
COPY data_engineering/warehouse /opt/valetiq/data_engineering/warehouse
COPY data_engineering/airflow/dags /opt/valetiq/dags
ENV PYTHONPATH=/opt/valetiq AIRFLOW__CORE__DAGS_FOLDER=/opt/valetiq/dags
