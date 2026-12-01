"""Build and exercise a fresh, private Phase 4 project and leave its volumes for inspection."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
from time import monotonic, sleep

import httpx

from verify_operational_stack import VerificationStack, response, smoke_journey, wait_ready

EXPECTED = [
    "vehicle.requested", "valet.assigned", "vehicle.received", "vehicle.inspected",
    "vehicle.assigned", "vehicle.parked", "retrieval.requested", "valet.assigned",
    "retrieval.started", "vehicle.ready", "vehicle.handed_over", "review.submitted",
]


def await_result(check, timeout=120):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        result = check()
        if result is not None:
            return result
        sleep(2)
    raise RuntimeError("timed out waiting for expected streaming state")


def complete_journey(client, journey):
    guest, valet, path = (journey[key] for key in ("guest", "valet", "session_path"))
    response(client, "GET", "/api/v1/platform/health", 401)
    response(client, "GET", "/api/v1/platform/health", 403, headers=valet)
    response(client, "POST", "/api/customer/ticket/retrieve", 200, headers=guest)
    response(client, "POST", "/api/customer/ticket/retrieve", 409, headers=guest)
    for stage in ("RETRIEVING", "ON_THE_WAY", "READY_FOR_PICKUP"):
        response(client, "POST", f"{path}/retrieval-progress", 200, json={"stage": stage}, headers=valet)
    code = response(client, "GET", "/api/customer/ticket/handover-code", 200, headers=guest).json()["otp"]
    response(client, "POST", f"{path}/verify-handover", 200, json={"otp": code}, headers=valet)
    ratings = {f"{name}_rating": 5 for name in (
        "overall", "waiting_time", "staff_behavior", "vehicle_handling", "communication")}
    response(client, "POST", "/api/customer/ticket/review", 201, json=ratings, headers=guest)
    response(client, "POST", "/api/customer/ticket/review", 409, json=ratings, headers=guest)


def module(stack, module_name, *args, **options):
    result = stack.compose("exec", "-T", "relay", "python", "-m", module_name, *args, check=False, **options)
    return json.loads(result.stdout) if result.stdout.strip() else None


def verify_synthetic(stack, label, size, *, restart=False, duplicate_id=None):
    name = "data_engineering.kafka.verify_workload"
    if restart:
        stack.compose("stop", "spark_stream")
    duplicate_flags = ["--duplicate-id", duplicate_id] if duplicate_id else []
    receipt = module(stack, name, "--publish", label, "--size", str(size), *duplicate_flags)
    assert receipt and receipt["events"] == size
    before = monotonic()
    if restart:
        stack.compose("up", "-d", "--force-recreate", "--no-deps", "spark_stream")

    def inspect():
        result = module(stack, name, input_data=json.dumps(receipt).encode())
        return result if result and result["ready"] else None

    result = await_result(inspect, timeout=240 if restart else 120)
    assert result["counts"] == {"validated": size, "duplicates": 2 if duplicate_id else 1, "quarantined": 1}, result
    assert result["silver"] == size and result["late_event_age_at_recording_days"] == 30
    print(json.dumps({"benchmark": label, **result, **{key: receipt[key] for key in
          ("events", "messages", "bytes", "production_seconds", "publication_seconds")},
          "publication_to_observed_seconds": round(monotonic() - before, 2)}), flush=True)
    return receipt["event_ids"][0]


def verify_replay(stack):
    topic = "valetiq.replay." + stack.project
    stack.compose("exec", "-T", "kafka", "/opt/kafka/bin/kafka-topics.sh",
                  "--bootstrap-server", "kafka:9092", "--create", "--if-not-exists",
                  "--topic", topic, "--partitions", "3", "--replication-factor", "1")
    name = "data_engineering.kafka.replay_sample"
    selection = ("--bronze", "/stream/events.sqlite", "--limit", "25")
    dry_run = module(stack, name, *selection)
    assert dry_run == {"valid_records": 25, "published": 0}
    receipt = module(stack, name, *selection, "--publish-to", topic)
    assert receipt == {"valid_records": 25, "published": 25}
    run = stack.compose("run", "--rm", "--no-deps", "-e", f"KAFKA_EVENT_TOPIC={topic}",
                        "-e", "STREAM_DATA_DIR=/replay", "-e", "STREAM_STATUS_DIR=/replay",
                        "-v", f"{stack.project}_replay:/replay", "spark_stream",
                        "--mode", "available-now", timeout=240)
    batches = [json.loads(line) for line in run.stdout.decode().splitlines()
               if line.startswith('{"component": "spark"')]
    assert sum(batch["received"] for batch in batches) == 25
    assert sum(batch["quarantined"] for batch in batches) == 0
    print(json.dumps({"replay_dry_run": dry_run, "replay_receipt": receipt, "available_now_batches": batches}), flush=True)


def verify_broker_storage(stack):
    offsets = ("exec", "-T", "kafka", "/opt/kafka/bin/kafka-get-offsets.sh",
               "--bootstrap-server", "kafka:9092", "--topic", stack.settings["KAFKA_EVENT_TOPIC"], "--time", "latest")
    before = stack.compose(*offsets).stdout.decode().splitlines()
    stack.compose("stop", "spark_stream", "relay")
    stack.compose("up", "-d", "--no-build", "--no-deps", "--force-recreate", "--wait", "kafka")
    after = stack.compose(*offsets).stdout.decode().splitlines()
    assert len(before) == 3 and sorted(before) == sorted(after)
    print(json.dumps({"persisted_broker_offsets": after}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--relay-only", action="store_true", help="Exercise the lifecycle up to the broker.")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="valetiq-stream-") as directory:
        stack = VerificationStack(Path(directory))
        stack.profiles.append("streaming")
        stack.settings.update({"STREAMING_ENABLED": "true",
                               "KAFKA_EVENT_TOPIC": "valetiq.test." + stack.project})
        stack.write_env()
        print(f"Disposable project {stack.project}", flush=True)
        try:
            stack.compose("config", "--quiet")
            workers = ["relay"] if args.relay_only else ["relay", "spark_stream"]
            stack.compose("build", "backend", "admin_dashboard", *workers, timeout=1800)
            stack.compose("up", "-d", "--wait", "--wait-timeout", "150", "admin_dashboard", *workers, timeout=220)
            stack.verify_port_bindings()
            stack.integration_tests()
            with httpx.Client(base_url=stack.origin, timeout=10, trust_env=False) as client:
                wait_ready(client, database=True, redis=True)
                # Integration fixtures share the disposable stack and may have published
                # unrelated events. Let them drain before measuring the outage journey.
                await_result(lambda: module(stack, "data_engineering.kafka.verify_workload",
                                            "--outbox-drained"))
                stack.compose("stop", "kafka")
                journey = smoke_journey(stack, client)
                complete_journey(client, journey)
                health = lambda: response(client, "GET", "/api/v1/platform/health", 200, headers=journey["admin"]).json()
                before = await_result(lambda: module(stack, "data_engineering.kafka.verify_workload",
                                                     "--outage-session", journey["session_id"]))
                assert before["pending"] == len(EXPECTED)
                assert before["last_confirmed_publication_at"] is None
                assert health()["outbox"]["pending"] == len(EXPECTED)
                print(json.dumps({"kafka_outage": before}), flush=True)
                stack.compose("kill", "relay")
                recovery = monotonic()
                stack.compose("up", "-d", "--force-recreate", "--no-deps", "--wait", "kafka")
                probe = stack.compose("run", "--rm", "--no-deps", "relay", "python", "-m",
                                      "data_engineering.kafka.verify_workload",
                                      "--ack-without-receipt", journey["session_id"])
                simulated = json.loads(probe.stdout)
                stack.compose("up", "-d", "--force-recreate", "--no-deps", *workers)
                expected_flags = [item for kind in EXPECTED for item in ("--expect", kind)]
                if args.relay_only:
                    expected_flags.append("--kafka-only")

                def reconcile():
                    result = module(stack, "data_engineering.reconcile", journey["session_id"], *expected_flags)
                    return result if result and not result["differences"] else None

                result = await_result(reconcile, timeout=180)
                assert result["committed"] == len(EXPECTED) == len(result["reconciled"])
                replayed = next(item for item in result["reconciled"] if item["event_id"] == simulated["event_id"])
                assert replayed["kafka_position"][:2] == simulated["unrecorded_receipt"][:2]
                assert replayed["kafka_position"][2] > simulated["unrecorded_receipt"][2]
                if not args.relay_only:
                    assert replayed["bronze_disposition"] == "duplicates"
                print(json.dumps({"simulated_crash_window": simulated}), flush=True)
                print(json.dumps({"outage_recovery_seconds": round(monotonic() - recovery, 2), **result}), flush=True)
                if not args.relay_only:
                    duplicate_id = verify_synthetic(stack, "live-120", 120)
                    verify_synthetic(stack, "restart-1200", 1200, restart=True, duplicate_id=duplicate_id)
                print(json.dumps({"finished_at": datetime.now(timezone.utc).isoformat(),
                                  "platform_health": health()}), flush=True)
                if not args.relay_only:
                    verify_replay(stack)
                    verify_broker_storage(stack)
        except Exception:
            logs = stack.compose("logs", "--tail", "35", "relay", "spark_stream", check=False)
            tail = (logs.stdout + logs.stderr).decode(errors="replace")[-6000:]
            for credential in stack.credentials:
                tail = tail.replace(credential, "<redacted>")
            print(tail, flush=True)
            raise
        finally:
            stack.compose("down", check=False)


if __name__ == "__main__":
    main()
