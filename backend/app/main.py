"""ValetIQ FastAPI Application Entrypoint with Production Middleware, Health Probes & Workers."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path
import sys
from fastapi import Depends, FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Ensure repository root is importable for sibling packages (e.g. machine_learning/)
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.api.v1.customer import router as customer_router
from app.api.v1.router import api_router
from app.api.ws import ws_router
from app.core.config import get_settings
from app.core.middleware import ProductionHardeningMiddleware, metrics
from app.core.redis_client import get_redis
from app.database.session import AsyncSessionLocal, Base, engine, get_db
import app.models  # noqa: F401  Ensure all ORM models are registered on Base.metadata
from app.services.notification_service import process_due_reminders


async def _reminder_worker_loop(interval_sec: int) -> None:
    while True:
        try:
            async with AsyncSessionLocal() as db:
                await process_due_reminders(db)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        await asyncio.sleep(interval_sec)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.validate_production_safety()
    settings.ensure_media_dir()

    if settings.DATABASE_URL.startswith("sqlite"):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            # Ensure new QR/customer columns exist on pre-existing SQLite dev DBs
            for stmt in (
                "ALTER TABLE businesses ADD COLUMN qr_token VARCHAR(64)",
                "ALTER TABLE businesses ADD COLUMN qr_active BOOLEAN NOT NULL DEFAULT 1",
                "ALTER TABLE vehicles ADD COLUMN vehicle_color VARCHAR(32)",
                "ALTER TABLE valet_sessions ADD COLUMN customer_token VARCHAR(64)",
                "ALTER TABLE valet_sessions ADD COLUMN request_channel VARCHAR(24) NOT NULL DEFAULT 'QR_WEB'",
            ):
                try:
                    await conn.execute(text(stmt))
                except Exception:
                    pass
            try:
                import secrets as _sec
                rows = (await conn.execute(text("SELECT business_id FROM businesses WHERE qr_token IS NULL"))).fetchall()
                for (bid,) in rows:
                    await conn.execute(
                        text("UPDATE businesses SET qr_token = :tok WHERE business_id = :bid"),
                        {"tok": _sec.token_urlsafe(16), "bid": bid},
                    )
            except Exception:
                pass

    worker_task = None
    if settings.ENABLE_BACKGROUND_WORKERS:
        worker_task = asyncio.create_task(_reminder_worker_loop(settings.REMINDER_POLL_INTERVAL_SEC))

    try:
        yield
    finally:
        if worker_task is not None:
            worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ValetIQ Operations API",
        description="Intelligent Valet Parking & Multi-Facility Orchestration Platform",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(ProductionHardeningMiddleware)

    # In dev mode: allow any LAN device (phone scanning QR) to call /api
    cors_origins = settings.CORS_ORIGINS
    if settings.APP_ENV.lower() != "production":
        cors_origins = ["*"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=cors_origins != ["*"],
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    media_dir = settings.ensure_media_dir()
    app.mount("/uploads", StaticFiles(directory=str(media_dir)), name="uploads")

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    app.include_router(customer_router, prefix="/api")
    app.include_router(ws_router)

    customer_dist = REPO_ROOT / "frontend" / "customer_web" / "dist"
    if (customer_dist / "index.html").exists():
        app.mount("/valet/assets", StaticFiles(directory=str(customer_dist / "assets")), name="customer-assets")

        @app.get("/valet", tags=["Customer Web App"])
        @app.get("/valet/{full_path:path}", tags=["Customer Web App"])
        async def customer_web_spa(full_path: str = ""):
            return FileResponse(customer_dist / "index.html")

    @app.get("/health", tags=["Health"])
    @app.get("/health/live", tags=["Health"])
    async def liveness():
        return {"status": "ok", "service": settings.APP_NAME, "env": settings.APP_ENV}

    @app.get("/health/ready", tags=["Health"])
    async def readiness(db: AsyncSession = Depends(get_db)):
        db_ok = False
        redis_ok = False
        try:
            await db.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False

        try:
            redis = await get_redis()
            redis_ok = bool(await redis.ping())
        except Exception:
            redis_ok = False

        ready = db_ok and redis_ok
        code = status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE
        return JSONResponse(
            status_code=code,
            content={"ready": ready, "database": db_ok, "redis": redis_ok},
        )

    @app.get("/metrics", tags=["Observability"])
    async def get_metrics():
        return metrics.snapshot()

    return app


app = create_app()
