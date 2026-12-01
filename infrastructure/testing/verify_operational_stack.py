"""Verify the operational stack with synthetic identities and isolated Docker resources."""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile
import time
from urllib.parse import quote, urlsplit

import httpx
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_ORIGIN = "https://valetiq-verification.example.test"
BUSINESS_NAME = "ValetIQ Verification Venue"
ADMIN_EMAIL = "operations-smoke@example.com"
VALET_EMAIL = "valet-smoke@example.com"
PHOTO = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAC0lEQVR4nGNgQAYAAA4AAamRc7EAAAAASUVORK5CYII=")
_CREATE_ADMIN = """
import asyncio
import sys
from app.core.security import hash_password
from app.database.session import AsyncSessionLocal
from app.models import User
from app.models.enums import UserRole

async def create():
    async with AsyncSessionLocal.begin() as db:
        db.add(User(email="operations-smoke@example.com", phone="+15550102000",
                    password_hash=hash_password(sys.stdin.read()), role=UserRole.SUPER_ADMIN))

asyncio.run(create())
"""


def _local_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class VerificationStack:
    def __init__(self, directory: Path):
        suffix = secrets.token_hex(5)
        self.project = f"valetiq-verify-{suffix}"
        self.database = f"valetiq_test_{suffix}"
        self.env_file = directory / "isolated.env"
        self.origin = f"http://127.0.0.1:{_local_port()}"
        self.postgres_password = secrets.token_hex(24)
        redis_password = secrets.token_hex(24)
        self.credentials = [self.postgres_password, redis_password, secrets.token_hex(32), secrets.token_hex(32)]
        self.profiles = ["app"]
        self.settings = {
            "POSTGRES_USER": "valetiq_verify",
            "POSTGRES_DB": self.database,
            "POSTGRES_PASSWORD": self.postgres_password,
            "DATABASE_URL": self.database_url(self.database),
            "REDIS_PASSWORD": redis_password,
            "REDIS_URL": f"redis://:{redis_password}@redis:6379/0",
            "SECRET_KEY": self.credentials[2],
            "OTP_HMAC_SECRET": self.credentials[3],
            "PUBLIC_BASE_URL": PUBLIC_ORIGIN,
            "CORS_ORIGINS": json.dumps([PUBLIC_ORIGIN]),
            "ENABLE_BACKGROUND_WORKERS": "false",
            "GATEWAY_PORT": str(urlsplit(self.origin).port),
        }
        self.write_env()

    def database_url(self, name: str) -> str:
        return f"postgresql+asyncpg://valetiq_verify:{self.postgres_password}@postgres:5432/{name}"

    def write_env(self, **overrides):
        self.env_file.write_text(
            "".join(f"{key}={value}\n" for key, value in (self.settings | overrides).items()),
            encoding="utf-8",
        )

    def compose(self, *args, check=True, input_data=None, timeout=180):
        env = {key: value for key, value in os.environ.items() if key not in self.settings}
        result = subprocess.run(
            [
                "docker", "compose", "-p", self.project, "--env-file", str(self.env_file),
                "-f", "docker-compose.yml", "-f", "docker-compose.production.yml",
                *(argument for profile in self.profiles for argument in ("--profile", profile)), *args,
            ],
            cwd=ROOT, env=env, input=input_data, capture_output=True, timeout=timeout,
        )
        if check and result.returncode:
            output = (result.stdout + result.stderr).decode(errors="replace")
            for credential in self.credentials:
                output = output.replace(credential, "<redacted>")
            raise RuntimeError(f"Compose {args[0]} failed\n{output[-3500:]}")
        return result

    def verify_configuration(self):
        self.compose("config", "--quiet")
        for name in ("SECRET_KEY", "OTP_HMAC_SECRET"):
            self.write_env(**{name: ""})
            failed = self.compose("config", "--quiet", check=False)
            assert failed.returncode != 0 and name.encode() in failed.stderr
            assert all(secret.encode() not in failed.stderr for secret in self.credentials)
        self.write_env()
        print("Production config accepted valid inputs and rejected missing signing secrets.", flush=True)

    def verify_port_bindings(self):
        for service in ("postgres", "redis", "backend", "admin_dashboard"):
            container = self.compose("ps", "-q", service).stdout.decode().strip()
            result = subprocess.check_output([
                "docker", "inspect", "--format", "{{json .HostConfig.PortBindings}}", container,
            ], timeout=15)
            bindings = json.loads(result)
            if service == "admin_dashboard":
                assert bindings == {"80/tcp": [{"HostIp": "127.0.0.1", "HostPort": self.settings["GATEWAY_PORT"]}]}
            else:
                assert not bindings, f"{service} should have no host binding"

    def integration_tests(self):
        result = self.compose(
            "run", "--rm", "--no-deps", "-e", "VALETIQ_INTEGRATION=1",
            "-e", "VALETIQ_LEGACY_SCHEMA=/fixtures/schema.sql",
            "-v", f"{ROOT / 'backend/integration_tests'}:/integration:ro",
            "-v", f"{ROOT / 'docs/database/schema.sql'}:/fixtures/schema.sql:ro",
            "backend", "python", "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q", "/integration",
        )
        summary = result.stdout.decode(errors="replace").strip().splitlines()[-1]
        print(f"PostgreSQL and Redis integration suite: {summary}", flush=True)

    def verify_weak_secret_refusal(self):
        replacement = "dev-disposable-placeholder"
        failed = self.compose(
            "run", "--rm", "--no-deps", "-e", f"SECRET_KEY={replacement}", "backend",
            check=False, timeout=30,
        )
        assert failed.returncode != 0 and b"strong SECRET_KEY" in failed.stderr
        assert replacement.encode() not in failed.stderr
        print("Backend lifespan rejected a development secret without logging its value.", flush=True)

    def verify_backup(self, session_id: str):
        restored = f"{self.database}_restore"
        backup = self.compose(
            "exec", "-T", "postgres", "pg_dump", "-Fc", "-U", "valetiq_verify", self.database
        ).stdout
        self.compose("exec", "-T", "postgres", "createdb", "-U", "valetiq_verify", restored)
        self.compose(
            "exec", "-T", "postgres", "pg_restore", "--exit-on-error", "--no-owner",
            "-U", "valetiq_verify", "-d", restored, input_data=backup,
        )
        self.compose(
            "run", "--rm", "--no-deps", "-e", f"DATABASE_URL={self.database_url(restored)}",
            "migrate", "python", "-m", "app.database.migrate", "check",
        )
        result = self.compose(
            "exec", "-T", "postgres", "psql", "-U", "valetiq_verify", "-d", restored, "-Atc",
            f"SELECT count(*) FROM valet_sessions WHERE session_id = '{session_id}'",
        )
        assert result.stdout.strip() == b"1"
        print("PostgreSQL backup restored into a second disposable database and preserved the session.", flush=True)


def response(client: httpx.Client, method: str, path: str, expected: int, **options) -> httpx.Response:
    result = client.request(method, path, **options)
    if result.status_code != expected:
        # Failure output omits paths, bodies, and headers that might contain capabilities.
        code = result.headers.get("X-Request-ID", "unavailable")
        raise AssertionError(f"{method} returned {result.status_code}, expected {expected} (request ID {code})")
    return result


def wait_ready(client: httpx.Client, *, database: bool, redis: bool, timeout=40):
    expected = {"ready": database and redis, "database": database, "redis": redis}
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = client.get("/health/ready")
            if result.status_code == (200 if expected["ready"] else 503) and result.json() == expected:
                response(client, "GET", "/health/live", 200)
                return
        except (httpx.TransportError, ValueError):
            pass
        time.sleep(0.5)
    raise AssertionError(f"Readiness did not reach database={database}, redis={redis}")


def asset_check(client: httpx.Client, path: str, prefix: str):
    document = response(client, "GET", path, 200)
    assert "text/html" in document.headers.get("content-type", "")
    assets = re.findall(r'(?:src|href)="(' + re.escape(prefix) + r'[^"]+)"', document.text)
    assert any(asset.endswith(".js") for asset in assets)
    for asset in assets:
        result = response(client, "GET", asset, 200)
        assert result.content and "text/html" not in result.headers.get("content-type", "")


def open_socket(client, url: str, headers: dict, *, business: str | None = None):
    if business is None:
        ticket = response(client, "POST", "/api/customer/ws-ticket", 200, headers=headers).json()
    else:
        ticket = response(client, "POST", "/api/v1/ws-ticket", 200, headers=headers,
                          json={"scope": "admin", "business_id": business}).json()
    return connect(url, open_timeout=10, proxy=None, subprotocols=[ticket["protocol"], ticket["ticket"]])


def smoke_journey(stack, client):
    admin_password, valet_password = secrets.token_hex(18), secrets.token_hex(18)
    stack.compose("exec", "-T", "backend", "python", "-c", _CREATE_ADMIN, input_data=admin_password.encode())
    login = {"email": ADMIN_EMAIL, "password": admin_password}
    auth = response(client, "POST", "/api/v1/auth/login", 200, json=login).json()
    admin = {"Authorization": f"Bearer {auth['access_token']}"}
    business = response(client, "POST", "/api/v1/businesses", 201, headers=admin, json={
        "business_code": "SMOKE-VENUE", "business_name": BUSINESS_NAME,
        "business_type": "CAFE", "address": "Verification address",
    }).json()["business_id"]
    facility = response(client, "POST", "/api/v1/facilities", 201, headers=admin, json={
        "facility_name": "Smoke Parking", "address": "Verification lot", "total_capacity": 2,
    }).json()["facility_id"]
    response(client, "POST", "/api/v1/facilities/link", 201, headers=admin, json={
        "business_id": business, "facility_id": facility, "distance_meters": 150,
        "walking_time_sec": 90, "driving_time_sec": 45,
    })
    response(client, "POST", f"/api/v1/facilities/{facility}/spaces/bulk", 201, headers=admin, json={
        "zone": "A", "row_label": "1", "start_slot": 1, "end_slot": 2,
    })
    response(client, "POST", "/api/v1/auth/users", 201, headers=admin, json={
        "email": VALET_EMAIL, "phone": "+15550102001", "password": valet_password, "role": "VALET",
        "business_id": business, "employee_name": "Smoke Valet",
    })
    valet_auth = response(client, "POST", "/api/v1/auth/login", 200, json={
        "email": VALET_EMAIL, "password": valet_password,
    }).json()
    valet = {"Authorization": f"Bearer {valet_auth['access_token']}"}
    response(client, "PATCH", "/api/v1/valets/me/status", 200, headers=valet, json={"availability_status": "AVAILABLE"})

    qr = response(client, "GET", f"/api/v1/businesses/{business}/qr", 200, headers=admin).json()
    qr_path = urlsplit(qr["qr_url"]).path
    assert qr["qr_url"] == PUBLIC_ORIGIN + qr_path and qr_path.startswith("/valet/")
    asset_check(client, "/", "/assets/")
    asset_check(client, qr_path, "/valet/assets/")
    asset_check(client, qr_path, "/valet/assets/")
    lookup = response(client, "GET", f"/api/customer/business/{quote(qr['qr_token'])}", 200)
    assert lookup.json()["business_name"] == BUSINESS_NAME

    ws_origin = stack.origin.replace("http://", "ws://", 1)
    ws_url = f"{ws_origin}/ws/admin/{business}"
    with open_socket(client, ws_url, admin, business=business) as websocket:
        ticket = response(client, "POST", "/api/customer/requests", 201, json={
            "business_identifier": qr["qr_token"], "registration_number": "TEST0201",
            "vehicle_type": "SEDAN", "vehicle_model": "Synthetic sedan",
        }).json()
        event = json.loads(websocket.recv(timeout=10))
    listed = response(client, "GET", "/api/v1/sessions", 200, headers=admin).json()
    session = next((entry for entry in listed if entry["ticket_code"] == ticket["ticket_code"]), None)
    assert session is not None
    session_id = session["session_id"]
    assert ticket["assigned_valet"]["employee_name"] == "Smoke Valet"
    assert event["type"] == "session.updated" and event["data"]["session_id"] == session_id
    path = f"/api/v1/sessions/{session_id}"
    customer_token = ticket["customer_token"]
    guest = {"Authorization": f"Bearer {customer_token}"}
    with open_socket(client, f"{ws_origin}/ws/customer", guest) as websocket:
        response(client, "POST", f"{path}/collect", 200, headers=valet, json={"fuel_level_pct": 70})
        update = json.loads(websocket.recv(timeout=10))
        assert update["type"] == "session.updated" and update["data"]["session_id"] == session_id
    photo = response(client, "POST", f"{path}/photos", 200, headers=valet, files={
        "file": ("synthetic.png", PHOTO, "image/png"),
    }).json()["photo_url"]
    response(client, "POST", f"{path}/confirm-parked", 200, headers=valet, json={})
    customer = response(client, "GET", "/api/customer/ticket", 200, headers=guest).json()
    assert customer["session_status"] == "PARKED"
    response(client, "GET", photo, 401)
    photo_bytes = response(client, "GET", photo, 200, headers=admin).content
    assert photo_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    logs = stack.compose("logs", "--no-log-prefix", "backend", "admin_dashboard")
    request_secrets = (auth["access_token"], ticket["customer_token"], qr["qr_token"])
    assert all(secret.encode() not in logs.stdout + logs.stderr for secret in (*request_secrets, *stack.credentials))
    print("Admin and QR assets, REST, authenticated WebSocket, ticket, assignment, inspection and parking passed.", flush=True)

    return {
        "admin": admin, "auth": auth, "login": login, "qr_path": qr_path, "ws_url": ws_url,
        "valet": valet, "guest": guest,
        "session_id": session_id, "session_path": path, "photo": photo, "photo_bytes": photo_bytes,
        "ticket_code": ticket["ticket_code"], "business_id": business,
    }


def verify_recovery(stack, client, journey):
    stack.verify_weak_secret_refusal()
    backend_before = stack.compose("ps", "-q", "backend").stdout
    with open_socket(client, journey["ws_url"], journey["admin"], business=journey["business_id"]) as websocket:
        stack.compose("stop", "redis")
        wait_ready(client, database=True, redis=False)
        denied = response(client, "POST", "/api/v1/auth/login", 503, json=journey["login"])
        assert denied.json()["detail"]["code"] == "RATE_LIMIT_UNAVAILABLE"
        response(client, "GET", journey["session_path"], 200, headers=journey["admin"])
        try:
            websocket.recv(timeout=12)
        except ConnectionClosed as closed:
            assert closed.rcvd is not None and closed.rcvd.code == 1013
        else:
            raise AssertionError("Expected the Redis-dependent WebSocket to close")
    stack.compose("start", "redis")
    wait_ready(client, database=True, redis=True)
    response(client, "POST", "/api/v1/auth/login", 200, json=journey["login"])
    with open_socket(client, journey["ws_url"], journey["admin"], business=journey["business_id"]) as reconnected:
        assert reconnected.subprotocol == "valetiq.v1"
    assert stack.compose("ps", "-q", "backend").stdout == backend_before
    print("Redis outage returned readiness and login 503 and closed the socket with 1013. Reads continued and a fresh socket reconnected.", flush=True)

    stack.compose("stop", "postgres")
    wait_ready(client, database=False, redis=True)
    response(client, "GET", journey["session_path"], 500, headers=journey["admin"])
    stack.compose("start", "postgres")
    wait_ready(client, database=True, redis=True)
    response(client, "GET", journey["session_path"], 200, headers=journey["admin"])
    print("PostgreSQL outage produced readiness 503 and recovered with the same backend.", flush=True)

    stack.compose("restart", "backend")
    wait_ready(client, database=True, redis=True)
    response(client, "GET", journey["session_path"], 200, headers=journey["admin"])
    stack.verify_backup(journey["session_id"])

    # Remove only these UUID-scoped test containers and keep every volume.
    stack.compose("down")
    stack.write_env(DATABASE_URL=stack.database_url(f"{stack.database}_does_not_exist"))
    blocked = stack.compose("up", "-d", "--no-build", "admin_dashboard", check=False, timeout=100)
    assert blocked.returncode and b"migrate" in blocked.stderr.lower()
    running = stack.compose("ps", "--status", "running", "--services").stdout.splitlines()
    assert b"backend" not in running and b"admin_dashboard" not in running
    stack.write_env()
    stack.compose("up", "--no-build", "--wait", "--wait-timeout", "120")
    wait_ready(client, database=True, redis=True)
    response(client, "GET", journey["session_path"], 200, headers=journey["admin"])
    assert response(client, "GET", journey["photo"], 200, headers=journey["admin"]).content == journey["photo_bytes"]
    print("Migration failure gated startup. Corrected configuration restored service, ticket and photo after replacement.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recovery", action="store_true", help="Exercise restart, dependency failure and backup restore.")
    parser.add_argument("--chrome", type=Path, help="Verify rendered deep links and the admin session in headless Chrome.")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="valetiq-stack-") as directory:
        stack = VerificationStack(Path(directory))
        print(f"Disposable Compose project {stack.project} at {stack.origin}", flush=True)
        try:
            stack.verify_configuration()
            stack.compose("build", "backend", "admin_dashboard", timeout=600)
            stack.compose("up", "--no-build", "--wait", "--wait-timeout", "120")
            stack.verify_port_bindings()
            with httpx.Client(base_url=stack.origin, timeout=10, trust_env=False) as client:
                wait_ready(client, database=True, redis=True)
                stack.integration_tests()
                journey = smoke_journey(stack, client)
                if args.recovery:
                    verify_recovery(stack, client, journey)
                if args.chrome:
                    from verify_browser import verify_browser

                    verify_browser(args.chrome, stack.origin, journey, BUSINESS_NAME, Path(directory))
        finally:
            # All test volumes remain attached to this unique project name for inspection.
            stack.write_env()
            stack.compose("down", check=False)


if __name__ == "__main__":
    main()
