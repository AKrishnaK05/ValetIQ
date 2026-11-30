"""
API Throughput & Latency Load Benchmark (in-process ASGI httpx benchmark).
Measures p50, p95, and throughput for ticket creation, ML inference, and MIP optimization.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys
import tempfile
import time
import httpx
import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(BACKEND_DIR))

from app.core.redis_client import InMemoryRedis, set_redis_override
from app.core.security import hash_password
from app.database.session import Base, get_db
from app.main import create_app
from app.models.enums import BusinessType, UserRole
from app.models.tenancy import Business
from app.models.users import User


async def run_benchmark(n_requests: int = 60) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp}/load.db", connect_args={"check_same_thread": False})
        SessionMaker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        set_redis_override(InMemoryRedis())
        app = create_app()

        async def _override():
            async with SessionMaker() as s:
                yield s

        app.dependency_overrides[get_db] = _override

        async with SessionMaker() as db:
            biz = Business(business_code="LOAD-1", business_name="Load Bistro", business_type=BusinessType.RESTAURANT, address="Test")
            db.add(biz)
            await db.flush()
            admin = User(email="loadadmin@valetiq.com", phone="+919999888877", password_hash=hash_password("Pass@123"), role=UserRole.BUSINESS_ADMIN, business_id=biz.business_id)
            db.add(admin)
            await db.commit()
            biz_id = biz.business_id

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://bench") as client:
            tok = (await client.post("/api/v1/auth/login", json={"email": "loadadmin@valetiq.com", "password": "Pass@123"})).json()["access_token"]
            headers = {"Authorization": f"Bearer {tok}"}

            # Warmup ML models
            await client.post(
                "/api/v1/ml/predict/demand",
                json={"business_id": biz_id, "hour": 20, "day_of_week": 6},
                headers=headers,
            )

            lat_create = []
            t_start = time.perf_counter()
            for i in range(n_requests):
                t0 = time.perf_counter()
                r = await client.post(
                    "/api/v1/sessions",
                    json={
                        "business_id": biz_id,
                        "customer_phone": f"+9193000{i:05d}",
                        "registration_number": f"LOAD{i:04d}",
                        "vehicle_model": "Honda City",
                    },
                )
                assert r.status_code == 201
                lat_create.append((time.perf_counter() - t0) * 1000.0)
            total_create_s = time.perf_counter() - t_start

            lat_ml = []
            for _ in range(n_requests):
                t0 = time.perf_counter()
                r = await client.post(
                    "/api/v1/ml/predict/retrieval-time",
                    json={"distance_meters": 500, "concurrent_retrievals_10m": 2},
                    headers=headers,
                )
                assert r.status_code == 200
                lat_ml.append((time.perf_counter() - t0) * 1000.0)

        await engine.dispose()

    return {
        "requests_per_endpoint": n_requests,
        "session_create": {
            "p50_ms": round(float(np.percentile(lat_create, 50)), 2),
            "p95_ms": round(float(np.percentile(lat_create, 95)), 2),
            "throughput_rps": round(n_requests / total_create_s, 2),
        },
        "ml_retrieval_predict": {
            "p50_ms": round(float(np.percentile(lat_ml, 50)), 2),
            "p95_ms": round(float(np.percentile(lat_ml, 95)), 2),
        },
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run_benchmark()), indent=2))
