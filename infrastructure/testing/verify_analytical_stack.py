"""Verify Phase 5 in a fresh private Compose project; retain its disposable volumes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
import tempfile
from time import monotonic
from uuid import uuid4

import httpx

from verify_operational_stack import VerificationStack, _local_port, response, smoke_journey
from verify_streaming_stack import EXPECTED, await_result, complete_journey, module, verify_replay, verify_synthetic


def sql(stack, statement):
    return stack.compose("exec", "-T", "postgres", "psql", "-v", "ON_ERROR_STOP=1",
                         "-U", "valetiq_verify", "-d", stack.database, "-Atc",
                         statement).stdout.decode().strip()


def publish(stack, *flags):
    output = stack.compose("exec", "-T", "relay", "python", "-m",
                           "data_engineering.warehouse.publish", *flags)
    return json.loads(output.stdout)


def check_recovery(stack, manifest_run, session):
    script = """
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
import os
from data_engineering.event_contract import encode, make_event
from data_engineering.stream_store import record_batch
from data_engineering.warehouse.publish import connect_store, publish
import sqlite3

path = Path('/tmp/phase5-quality.sqlite')
with closing(connect_store('/stream/events.sqlite')) as upstream, closing(sqlite3.connect(path)) as target:
    upstream.backup(target)
with closing(sqlite3.connect(path)) as db:
    row = db.execute("SELECT aggregate_id,business_id,event_timestamp,recorded_at,topic,partition_id FROM silver WHERE aggregate_id=? AND event_type='vehicle.requested'", (os.environ['VERIFIED_SESSION'],)).fetchone()
session, business, occurred, recorded, topic, partition = row
event = make_event(event_id=str(uuid4()), event_type='vehicle.requested', business_id=str(uuid4()),
                   aggregate_id=session, event_timestamp=occurred, recorded_at=recorded, payload={})
record_batch(path, [SimpleNamespace(topic=topic, partition=partition, offset=2**40, kafka_timestamp=recorded,
                                    key=session.encode(), value=encode(event))])
for test_path in (path, '/tmp/phase5-missing.sqlite'):
    try:
        publish(os.environ['OUTBOX_PG_DSN'], test_path, topic)
    except RuntimeError:
        pass
    else:
        raise AssertionError('Expected failed publication')
"""
    stack.compose("exec", "-T", "-e", f"VERIFIED_SESSION={session}", "relay",
                  "python", "-", input_data=script.encode())
    assert sql(stack, "SELECT run_id FROM dw.run WHERE outcome='published' ORDER BY finished_at DESC LIMIT 1") == manifest_run
    assert sql(stack, "SELECT count(*) FROM dw.run WHERE outcome='failed'") == "2"


def check_interrupted_publication(stack, manifest_run):
    sql(stack, """
        CREATE FUNCTION dw.pause_publication_for_test() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN PERFORM pg_sleep(45); RETURN NEW; END $$;
        CREATE TRIGGER pause_publication_for_test BEFORE UPDATE ON dw.run FOR EACH ROW
        WHEN (NEW.outcome='published') EXECUTE FUNCTION dw.pause_publication_for_test()
    """)
    try:
        with ThreadPoolExecutor(max_workers=1) as worker:
            future = worker.submit(stack.compose, "exec", "-T", "relay", "python", "-m",
                                   "data_engineering.warehouse.publish", check=False, timeout=75)
            pid = await_result(lambda: sql(stack, """
                SELECT pid FROM pg_stat_activity WHERE wait_event='PgSleep'
                AND query LIKE '%UPDATE dw.run SET finished_at%'
            """) or None, timeout=25)
            assert sql(stack, "SELECT run_id FROM dw.run WHERE outcome='published' ORDER BY finished_at DESC LIMIT 1") == manifest_run
            assert sql(stack, f"SELECT pg_terminate_backend({int(pid)})") == "t"
            assert future.result().returncode != 0
    finally:
        sql(stack, "DROP TRIGGER pause_publication_for_test ON dw.run; DROP FUNCTION dw.pause_publication_for_test()")
    publish(stack)
    assert sql(stack, "SELECT count(*) FROM dw.run WHERE error_type='Interrupted'") == "1"
    print("Interrupted PostgreSQL publication preserved the prior snapshot and recovered.", flush=True)


def check_tenant_access(client, admin, journey, report_path, reviews_path):
    other = response(client, "POST", "/api/v1/businesses", 201, headers=admin, json={
        "business_code": "WAREHOUSE-OTHER", "business_name": "Other Verification Venue",
        "business_type": "CAFE", "address": "Fixture address",
    }).json()["business_id"]
    login = {"email": "warehouse-tenant@example.com", "password": secrets.token_hex(18)}
    response(client, "POST", "/api/v1/auth/users", 201, headers=admin, json={
        **login, "phone": "+15550102002", "role": "BUSINESS_ADMIN", "business_id": other,
    })
    auth = response(client, "POST", "/api/v1/auth/login", 200, json=login).json()
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    for path in (report_path, reviews_path):
        response(client, "GET", path, 403, headers=headers, params={"business_id": journey["business_id"]})
    assert response(client, "GET", reviews_path, 200, headers=headers).json()["items"] == []
    report = response(client, "GET", report_path, 200, headers=headers).json()
    assert report["arrivals_hourly"] == [] and report["network_capacity"] is None
    response(client, "GET", report_path, 403, headers=headers, params={"source": "synthetic"})


def check_late_retrieval(stack):
    program = """
import json,os,sys
from confluent_kafka import Producer
from data_engineering.event_contract import encode,make_event

topic = os.environ['KAFKA_EVENT_TOPIC']
assert topic.startswith('valetiq.test.')
events = json.loads(sys.argv[1])
producer = Producer({'bootstrap.servers':os.environ['KAFKA_BOOTSTRAP_SERVERS'],'acks':'all'})
acks = []
for values in events:
    event = make_event(**values,is_synthetic=True)
    producer.produce(topic,key=event['aggregate_id'].encode(),value=encode(event),
                     on_delivery=lambda error,_: acks.append(error is None))
assert producer.flush(15)==0 and acks==[True]*len(events)
"""
    session, business = str(uuid4()), str(uuid4())
    now = datetime.now(timezone.utc)
    requested = now - timedelta(days=30)
    def event(kind, offset, payload):
        return dict(event_id=str(uuid4()), event_type=kind, aggregate_id=session, business_id=business,
                    event_timestamp=(requested+timedelta(seconds=offset)).isoformat(),
                    recorded_at=now.isoformat(), payload=payload)
    def submit(events):
        stack.compose("exec","-T","relay","python","-",json.dumps(events),input_data=program.encode())
    def match(expected):
        def inspect():
            elapsed = publish(stack)
            found = sql(stack, f"SELECT count(*) FROM dw.fact_event WHERE session_id='{session}'")
            return elapsed if int(found) == expected else None
        return await_result(inspect, timeout=75)
    submit([event("vehicle.requested",-600,{}),
            event("retrieval.requested",0,{"triggered_by":"QR_WEB"})])
    match(2)
    predicate = f"WHERE business_id='{business}' AND source='synthetic'"
    assert sql(stack, "SELECT requests,eligible FROM dw.daily_retrieval "+predicate) == "1|0"
    ready = event("vehicle.ready",240,{})
    submit([ready,ready])
    late_run = match(3)
    assert sql(stack, "SELECT requests,eligible,mean_seconds::integer,within_sla FROM dw.daily_retrieval "
               +predicate) == "1|1|240|1"
    assert publish(stack,"--backfill")["reconciliation"] == late_run["reconciliation"]
    print(json.dumps({"historical_retrieval": {"before_eligible": 0, "after_eligible": 1,
                       "duration_seconds": 240, "late_run": late_run}}), flush=True)


def check_airflow(stack):
    print("Starting private Airflow metadata, scheduler and UI.", flush=True)
    stack.compose("up","-d","--no-build","--wait","--wait-timeout","180","airflow",timeout=240)
    output = stack.compose("exec","-T","airflow","airflow","dags","list-import-errors","-o","json").stdout
    assert json.loads(output) == []
    url = f"http://127.0.0.1:{stack.settings['AIRFLOW_PORT']}/health"
    def ui_health():
        try:
            result = httpx.get(url,timeout=3,trust_env=False)
            return result.json() if result.is_success and result.json()["scheduler"]["status"]=="healthy" else None
        except (httpx.TransportError, ValueError):
            return None
    assert await_result(ui_health, timeout=45)["metadatabase"]["status"] == "healthy"
    dag = "valetiq_medallion_pipeline"
    stack.compose("exec","-T","airflow","airflow","dags","unpause",dag)
    def state(query):
        return stack.compose("exec","-T","airflow_metadata","psql","-U","airflow","-d","airflow","-Atc",
                             query).stdout.decode().strip()
    stack.compose("exec","-T","airflow","airflow","dags","trigger",dag,"-r","phase5-runtime")
    assert await_result(lambda: state("SELECT state FROM dag_run WHERE run_id='phase5-runtime'") == "success" or None,
                        timeout=150)
    print("Airflow UI, scheduler and LocalExecutor published the triggered DAG run.", flush=True)
    anchor = sql(stack,"SELECT event_id FROM dw.cursor")
    sql(stack,"UPDATE dw.cursor SET event_id='00000000-0000-0000-0000-000000000000'")
    try:
        stack.compose("exec","-T","airflow","airflow","dags","trigger",dag,"-r","phase5-retry",
                      "--conf",'{"backfill":true}')
        assert await_result(lambda: state("""
            SELECT state FROM task_instance WHERE run_id='phase5-retry' AND task_id='validate_and_publish'
        """) == "up_for_retry" or None, timeout=90)
    finally:
        sql(stack,f"UPDATE dw.cursor SET event_id='{anchor}'")
    assert await_result(lambda: state("SELECT state FROM dag_run WHERE run_id='phase5-retry'") == "success" or None,
                        timeout=190)
    assert sql(stack, """
        SELECT count(*) FROM dw.run WHERE outcome='published'
        AND quality->>'airflow_run_id'='phase5-retry' AND quality->>'mode'='backfill'
    """) == "1"
    print("Airflow retried a failed cursor check and published one backfill.", flush=True)


def verify(stack, airflow):
    stack.compose("config", "--quiet")
    workers = ["backend", "admin_dashboard", "relay", "spark_stream"]
    if airflow:
        workers.append("airflow")
    stack.compose("build", *workers, timeout=1800)
    print("Images built. Starting operational and streaming services.", flush=True)
    stack.compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "150",
                  "admin_dashboard", "relay", "spark_stream", timeout=210)
    stack.verify_port_bindings()
    with httpx.Client(base_url=stack.origin, timeout=15, trust_env=False) as client:
        journey = smoke_journey(stack, client)
        complete_journey(client, journey)
        flags = [item for kind in EXPECTED for item in ("--expect", kind)]
        result = await_result(lambda: matching_journey(stack, journey, flags), timeout=180)
        session = journey["session_id"]
        first = publish(stack)
        assert first["reconciliation"]["gold_events"] == len(EXPECTED)
        assert sql(stack, f"SELECT count(*) FROM dw.session_metrics WHERE session_id='{session}' AND outcome='completed' AND retrieval_seconds>=0") == "1"
        assert sql(stack, f"SELECT count(*) FROM dw.fact_parking WHERE session_id='{session}' AND released_at>=parked_at") == "1"
        assert sql(stack, f"SELECT count(*) FROM dw.fact_workforce WHERE session_id='{session}' AND completed_at IS NOT NULL") == "2"
        assert sql(stack, f"SELECT count(*) FROM dw.review_metrics WHERE session_id='{session}' AND overall_rating=5") == "1"
        admin, valet = journey["admin"], journey["valet"]
        report_path = "/api/v1/analytics/warehouse"
        reviews_path = "/api/v1/analytics/reviews"
        response(client,"GET",report_path,401)
        response(client,"GET",report_path,403,headers=valet)
        response(client,"GET",reviews_path,403,headers=valet)
        before = monotonic()
        report = response(client,"GET",report_path,200,headers=admin).json()
        latency = round(monotonic()-before, 4)
        assert report["retrieval"]["eligible"] == 1 and sum(r["sessions"] for r in report["arrivals_hourly"]) == 1
        reviews = response(client,"GET",reviews_path,200,headers=admin,params={"limit":1}).json()
        assert reviews["items"][0]["session_id"] == session and reviews["next_offset"] is None
        assert response(client,"GET",reviews_path,200,headers=admin,params={"offset":1}).json()["items"] == []
        check_tenant_access(client, admin, journey, report_path, reviews_path)
        export = module(stack, "data_engineering.warehouse.export_bi", "/tmp/phase5-bi")
        assert export["run_id"] == first["run_id"]
        csv_code = """
import csv, sys
from pathlib import Path
root=Path('/tmp/phase5-bi')/sys.argv[1]
with (root/'sessions.csv').open(newline='') as file:
    rows=list(csv.DictReader(file))
assert len(rows)==1 and rows[0]['session_id']==sys.argv[2] and rows[0]['outcome']=='completed'
assert float(rows[0]['retrieval_seconds'])==float(sys.argv[3])
print(sum(file.stat().st_size for file in root.glob('*.csv')))
"""
        size = stack.compose("exec", "-T", "relay", "python", "-", export["generation"], session,
                             str(report["retrieval"]["mean_seconds"]), input_data=csv_code.encode()).stdout.decode().strip()
        same = publish(stack)
        assert same["silver_rows_read"] == 0
        check_recovery(stack, same["run_id"], session)
        assert response(client,"GET",report_path,200,headers=admin).json()["quality_status"] == "degraded"
        check_interrupted_publication(stack, same["run_id"])
        late = verify_synthetic(stack,"phase5-warehouse",120)
        next_run = publish(stack)
        assert next_run["silver_rows_read"] == 120
        historical = sql(stack, "SELECT coalesce(sum(sessions),0) FROM dw.daily_demand WHERE source='synthetic' AND request_date<current_date-28")
        assert historical == "1"
        backfill = publish(stack,"--backfill")
        assert backfill["silver_rows_read"] == 132 and backfill["reconciliation"]["gold_events"] == 132
        assert sql(stack, "SELECT coalesce(sum(sessions),0) FROM dw.daily_demand WHERE source='synthetic' AND request_date<current_date-28") == historical
        assert response(client,"GET",report_path,200,headers=admin).json()["retrieval"]["eligible"] == 1
        print(json.dumps({"journey": result, "initial": first, "unchanged": same, "incremental": next_run,
                          "backfill": backfill, "report_latency_seconds": latency,
                          "export_bytes": int(size), "late_synthetic_sample": late,
                          "warehouse_relation_bytes": int(sql(stack, """
                              SELECT sum(pg_total_relation_size(oid)) FROM pg_class
                              WHERE relnamespace='dw'::regnamespace AND relkind='r'
                          """))}), flush=True)
        check_late_retrieval(stack)
    verify_replay(stack)
    if airflow:
        check_airflow(stack)
    stack.integration_tests()


def matching_journey(stack, journey, flags):
    result = module(stack,"data_engineering.reconcile",journey["session_id"],*flags)
    return result if result and not result["differences"] else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--airflow", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="valetiq-phase5-") as temporary:
        stack = VerificationStack(Path(temporary))
        stack.profiles.append("streaming")
        if args.airflow:
            stack.profiles.append("airflow")
        stack.settings.update(STREAMING_ENABLED="true", WAREHOUSE_ENABLED="true",
                              AIRFLOW_PORT=str(_local_port()), KAFKA_EVENT_TOPIC=f"valetiq.test.{stack.project}")
        stack.write_env()
        print("Disposable project " + stack.project, flush=True)
        try:
            verify(stack, args.airflow)
        except Exception:
            print(stack.compose("ps", "-a", check=False).stdout.decode(errors="replace"), flush=True)
            for service in ("backend", "spark_stream", "airflow"):
                raw = stack.compose("logs", "--tail", "20", service, check=False).stdout.decode(errors="replace")
                for credential in stack.credentials:
                    raw = raw.replace(credential, "<redacted>")
                print("\n".join(line for line in raw.splitlines()
                                if "password" not in line.lower() and "secret" not in line.lower()), flush=True)
            raise
        finally:
            stack.compose("down", check=False)


if __name__ == "__main__":
    main()
