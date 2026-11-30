"""Production Observability, Structured JSON Logging, Correlation IDs, and Security Headers."""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.security_audit import request_id

logger = logging.getLogger("valetiq.http")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


class MetricsRegistry:
    """Lightweight process-level operational metrics for /metrics endpoint."""

    def __init__(self) -> None:
        self.started_at = time.time()
        self.total_requests = 0
        self.error_5xx_count = 0
        self.rate_limited_count = 0
        self.ml_fallbacks = 0
        self._latency_sum_ms = 0.0

    def record(self, status_code: int, duration_ms: float) -> None:
        self.total_requests += 1
        self._latency_sum_ms += duration_ms
        if status_code >= 500:
            self.error_5xx_count += 1
        elif status_code == 429:
            self.rate_limited_count += 1

    def snapshot(self) -> dict:
        avg_ms = (self._latency_sum_ms / self.total_requests) if self.total_requests else 0.0
        return {
            "uptime_seconds": round(time.time() - self.started_at, 2),
            "total_requests": self.total_requests,
            "error_5xx_count": self.error_5xx_count,
            "rate_limited_count": self.rate_limited_count,
            "ml_fallbacks": self.ml_fallbacks,
            "avg_latency_ms": round(avg_ms, 2),
        }


metrics = MetricsRegistry()


def _route_path(request: Request) -> str:
    # Log route templates so ticket credentials in URL paths stay out of logs.
    return getattr(request.scope.get("route"), "path", None) or "<unmatched>"


class ProductionHardeningMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        supplied_id = request.headers.get("X-Request-ID", "")
        req_id = supplied_id if re.fullmatch(r"[0-9a-fA-F]{32}", supplied_id) else uuid.uuid4().hex
        t0 = time.perf_counter()
        context = request_id.set(req_id)
        try:
            response = await call_next(request)
        except Exception as exc:
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            metrics.record(500, duration_ms)
            logger.error(
                json.dumps(
                    {
                        "event": "unhandled_exception",
                        "request_id": req_id,
                        "method": request.method,
                        "path": _route_path(request),
                        "duration_ms": duration_ms,
                        "error_type": type(exc).__name__,
                    }
                )
            )
            return JSONResponse(
                status_code=500,
                content={"detail": {"code": "INTERNAL_ERROR", "message": "Unexpected server error", "request_id": req_id}},
                headers={"X-Request-ID": req_id},
            )
        finally:
            request_id.reset(context)

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        metrics.record(response.status_code, duration_ms)

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(self)"
        if request.url.path.startswith(("/api/customer/", "/api/v1/auth/", "/api/v1/sessions", "/api/v1/ws-ticket", "/uploads/")):
            response.headers["Cache-Control"] = "private, no-store"

        logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": req_id,
                    "method": request.method,
                    "path": _route_path(request),
                    "status_code": response.status_code,
                    "outcome": "denied" if response.status_code in (401, 403) else "handled",
                    **(getattr(request.state, "security_actor", {}) if response.status_code in (401, 403) else {}),
                    "duration_ms": duration_ms,
                }
            )
        )
        return response
