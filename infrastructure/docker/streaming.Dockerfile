FROM python:3.11.13-slim-bookworm AS base
WORKDIR /app
ENV PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

FROM base AS relay
RUN python -m pip install --no-cache-dir --timeout 120 confluent-kafka==2.8.2 psycopg==3.2.6 psycopg-binary==3.2.6 typing-extensions==4.12.2
COPY data_engineering /app/data_engineering
CMD ["python", "-m", "data_engineering.kafka.outbox_relay"]

FROM base AS spark
ENV SPARK_LOCAL_IP=127.0.0.1
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/*
RUN python -m pip install --no-cache-dir --timeout 120 pyspark==3.5.5 py4j==0.10.9.7
COPY infrastructure/docker/spark-ivysettings.xml /tmp/spark-ivysettings.xml
RUN mkdir -p /stream /status /opt/kafka-jars \
    && printf 'from pyspark.sql import SparkSession\nSparkSession.builder.getOrCreate().stop()\n' > /tmp/resolve.py \
    && spark-submit --master 'local[1]' --conf spark.ui.enabled=false \
       --conf spark.jars.ivySettings=/tmp/spark-ivysettings.xml \
       --conf spark.jars.ivy=/tmp/stream-ivy \
       --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.5 /tmp/resolve.py \
    && cp /tmp/stream-ivy/jars/*.jar /opt/kafka-jars/ \
    && rm -rf /tmp/resolve.py /tmp/spark-ivysettings.xml /tmp/stream-ivy
COPY data_engineering /app/data_engineering
ENTRYPOINT ["spark-submit", "--driver-memory", "1g", "--driver-class-path", "/opt/kafka-jars/*", "/app/data_engineering/spark/streaming_events.py"]
CMD ["--mode", "continuous"]
