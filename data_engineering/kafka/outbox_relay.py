"""Bounded PostgreSQL outbox worker with per-record Kafka delivery receipts."""

import json
import os
import signal
from threading import Event
from uuid import uuid4

import psycopg
from confluent_kafka import KafkaException, Producer
from psycopg.rows import dict_row

from data_engineering.event_contract import InvalidEvent, adapt_outbox, encode
from data_engineering.platform_status import report

BATCH_SIZE = 32
LEASE_SECONDS = 60

CLAIM = """
WITH eligible AS (
    SELECT o.event_id FROM outbox_events o
    WHERE o.published_at IS NULL AND o.failed_at IS NULL
      AND (o.claim_until IS NULL OR o.claim_until <= now())
      AND (o.next_attempt_at IS NULL OR o.next_attempt_at <= now())
      AND NOT EXISTS (
          SELECT 1 FROM outbox_events prior
          WHERE prior.aggregate_id = o.aggregate_id AND prior.published_at IS NULL
            AND prior.failed_at IS NULL
            AND (prior.created_at, prior.event_id) < (o.created_at, o.event_id)
      )
    ORDER BY o.created_at, o.event_id LIMIT %s FOR UPDATE OF o SKIP LOCKED
)
UPDATE outbox_events o SET claim_token = %s, claim_until = now() + make_interval(secs => %s)
FROM eligible WHERE o.event_id = eligible.event_id
RETURNING o.*
"""


def deliver(producer, topic, rows):
    outcomes = {}
    for row in rows:
        event_id = row["event_id"]
        try:
            event = adapt_outbox(row)
        except InvalidEvent as exc:
            outcomes[event_id] = ("invalid_" + str(exc), None)
            continue

        def received(error, message, key=event_id):
            if error is None:
                outcomes[key] = (None, (message.topic(), message.partition(), message.offset()))
            else:
                outcomes[key] = ("kafka_delivery_failed", None)

        try:
            producer.produce(topic, key=event["aggregate_id"].encode(), value=encode(event), on_delivery=received)
        except (KafkaException, BufferError, ValueError):
            outcomes[event_id] = ("kafka_enqueue_failed", None)
    producer.flush(15)
    return outcomes


def process_batch(connection, producer, topic):
    token = str(uuid4())
    with connection.transaction():
        rows = connection.execute(CLAIM, (BATCH_SIZE, token, LEASE_SECONDS)).fetchall()
    if not rows:
        return {}
    outcomes = deliver(producer, topic, rows)
    counts = {"acknowledged": 0, "retry": 0, "terminal": 0, "lease_lost": 0}
    with connection.transaction():
        for row in rows:
            event_id = row["event_id"]
            error, receipt = outcomes.get(event_id, ("kafka_ack_timeout", None))
            if receipt:
                result = connection.execute("""
                    UPDATE outbox_events SET published_at=now(), kafka_topic=%s, kafka_partition=%s,
                      kafka_offset=%s, delivery_error=NULL, claim_token=NULL, claim_until=NULL, next_attempt_at=NULL
                    WHERE event_id=%s AND claim_token=%s
                """, (*receipt, event_id, token))
                outcome = "acknowledged"
            else:
                terminal = error.startswith("invalid_")
                delay = min(300, 2 ** min(9, row["retry_count"] + 1))
                result = connection.execute("""
                    UPDATE outbox_events SET retry_count=retry_count+1, delivery_error=%s,
                      failed_at=CASE WHEN %s THEN now() END,
                      next_attempt_at=CASE WHEN NOT %s THEN now() + make_interval(secs => %s) END,
                      claim_token=NULL, claim_until=NULL
                    WHERE event_id=%s AND claim_token=%s
                """, (error, terminal, terminal, delay, event_id, token))
                outcome = "terminal" if terminal else "retry"
            counts[outcome if result.rowcount else "lease_lost"] += 1
    print(json.dumps({"component": "relay", **counts}), flush=True)
    return counts


def main():
    stop = Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    producer = Producer({
        "bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"],
        "acks": "all", "enable.idempotence": True, "message.timeout.ms": 12000,
        "socket.connection.setup.timeout.ms": 5000, "request.timeout.ms": 5000,
        "linger.ms": 10, "compression.type": "lz4", "message.max.bytes": 131072,
        "log_level": 0,
    })
    topic = os.environ["KAFKA_EVENT_TOPIC"]
    try:
        while not stop.is_set():
            try:
                with psycopg.connect(os.environ["OUTBOX_PG_DSN"], row_factory=dict_row,
                                     autocommit=True, connect_timeout=5) as connection:
                    while not stop.is_set():
                        counts = process_batch(connection, producer, topic)
                        try:
                            metadata = producer.list_topics(timeout=2)
                            broker_topic = metadata.topics.get(topic)
                            available = bool(broker_topic and not broker_topic.error and broker_topic.partitions
                                             and all(partition.leader >= 0 for partition in broker_topic.partitions.values()))
                        except KafkaException:
                            available = False
                        report("relay", status="healthy" if available and not counts.get("retry") else "degraded",
                               kafka_available=available, batch=counts)
                        if not counts:
                            stop.wait(2)
            except psycopg.Error as exc:
                print(json.dumps({"component": "relay", "error": type(exc).__name__}), flush=True)
                report("relay", status="degraded", kafka_available=None)
                stop.wait(2)
    finally:
        report("relay", status="unavailable", kafka_available=None)


if __name__ == "__main__":
    main()
