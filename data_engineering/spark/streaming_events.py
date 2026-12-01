"""Kafka Structured Streaming with a transactional local analytical sink."""
import argparse
import json
import os
import signal
from pathlib import Path

from pyspark.sql import SparkSession

from data_engineering.platform_status import report
from data_engineering.stream_store import record_batch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["continuous", "available-now"], default="continuous")
    args = parser.parse_args()
    spark = (SparkSession.builder.appName("ValetIQ-Events").master("local[2]")
             .config("spark.sql.session.timeZone", "UTC")
             .config("spark.sql.shuffle.partitions", "3")
             .config("spark.ui.enabled", "false").getOrCreate())
    spark.sparkContext.setLogLevel("WARN")
    root = Path(os.environ.get("STREAM_DATA_DIR", "/stream"))
    topic = os.environ["KAFKA_EVENT_TOPIC"]
    source = (spark.readStream.format("kafka")
              .option("kafka.bootstrap.servers", os.environ["KAFKA_BOOTSTRAP_SERVERS"])
              .option("subscribe", topic).option("startingOffsets", "earliest")
              .option("maxOffsetsPerTrigger", "1000").option("failOnDataLoss", "true")
              .load().selectExpr("topic", "partition", "offset", "key", "value",
                                 "concat(replace(CAST(timestamp AS STRING), ' ', 'T'), 'Z') AS kafka_timestamp"))

    def persist(frame, batch_id):
        metrics = record_batch(root / "events.sqlite", frame.toLocalIterator())
        print(json.dumps({"component": "spark", "batch_id": batch_id, **metrics}), flush=True)
        nonlocal last_batch
        last_batch = {"batch_id": batch_id, **metrics}

    last_batch = {}
    writer = source.writeStream.foreachBatch(persist).option("checkpointLocation", str(root / "checkpoint"))
    writer = (writer.trigger(availableNow=True) if args.mode == "available-now"
              else writer.trigger(processingTime="5 seconds"))
    stop = False

    def request_stop(*_):
        nonlocal stop
        stop = True

    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, request_stop)
    report("spark", status="starting")
    query = writer.start()
    try:
        while not stop and not query.awaitTermination(2):
            progress = query.lastProgress or {}
            sources = progress.get("sources", [])
            offsets = ({key: sources[0].get(key) for key in ("startOffset", "endOffset", "latestOffset")}
                       if sources else {})
            report("spark", status="healthy" if progress else "starting", batch=last_batch,
                   offsets=offsets, query_status=query.status["message"],
                   input_rows=progress.get("numInputRows"),
                   processed_rows_per_second=progress.get("processedRowsPerSecond"))
        report("spark", status="unavailable", batch=last_batch)
    except Exception:
        report("spark", status="unavailable", batch=last_batch, query_status="query_failed")
        raise
    finally:
        if query.isActive:
            query.stop()
        spark.stop()


if __name__ == "__main__":
    main()
