"""ValetIQ FastAPI Application Entrypoint with Production Middleware, Health Probes & Workers."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path
import sys
from fastapi import Depends, FastAPI, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

# Ensure repository root is importable for sibling packages (e.g. machine_learning/)
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.api.v1.customer import router as customer_router
from app.api.v1.router import api_router
from app.api.v1.sessions import media_legacy_router
from app.api.ws import ws_router
from app.core.config import get_settings
from app.core.middleware import ProductionHardeningMiddleware, metrics
from app.core.redis_client import RedisError, close_redis, get_redis
from app.database.session import engine, get_db

logger = logging.getLogger("valetiq.http.dependencies")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.validate_deployment()
    settings.ensure_media_dir()

    try:
        yield
    finally:
        await close_redis()
        await engine.dispose()


async def _database_ready(db: AsyncSession) -> bool:
    try:
        async with asyncio.timeout(2):
            await db.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, OSError, TimeoutError):
        return False


async def _redis_ready() -> bool:
    try:
        async with asyncio.timeout(2):
            redis = await get_redis()
            return bool(await redis.ping())
    except (RedisError, OSError, TimeoutError):
        return False


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ValetIQ Operations API",
        description="Intelligent Valet Parking & Multi-Facility Orchestration Platform",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(ProductionHardeningMiddleware)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_, error: RequestValidationError):
        details = [{"loc": item["loc"], "msg": item["msg"], "type": item["type"]} for item in error.errors()]
        return JSONResponse(status_code=422, content={"detail": details})

    # In dev mode: allow any LAN device (phone scanning QR) to call /api
    cors_origins = settings.CORS_ORIGINS
    if settings.APP_ENV.lower() != "production":
        cors_origins = ["*"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=cors_origins != ["*"],
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key"],
    )

    app.include_router(media_legacy_router)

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
        db_ok, redis_ok = await asyncio.gather(_database_ready(db), _redis_ready())
        dependencies = (db_ok, redis_ok)
        previous = getattr(app.state, "dependencies", None)
        if dependencies != previous:
            app.state.dependencies = dependencies
            if not all(dependencies):
                logger.warning("Readiness dependency unavailable (database=%s, redis=%s)", db_ok, redis_ok)
            elif previous is not None:
                logger.info("Readiness dependencies recovered")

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
