"""Request logging and optional API protection helpers."""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Callable

from fastapi import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from src.config import Settings

log = logging.getLogger("landed.http")


class RequestTimingMiddleware(BaseHTTPMiddleware):
    """Log path, status, and duration for API routes."""

    def __init__(self, app: Callable, *, log_prefix: str = "") -> None:
        super().__init__(app)
        self._prefix = log_prefix

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path
        if not path.startswith("/api/"):
            return await call_next(request)
        t0 = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - t0) * 1000.0
        client = request.client.host if request.client else "—"
        log.info(
            "%s%s %s -> %s in %.0fms client=%s",
            self._prefix,
            request.method,
            path,
            response.status_code,
            ms,
            client,
        )
        return response


def extract_api_key(
    x_api_key: str | None,
    authorization: str | None,
) -> str | None:
    if x_api_key and str(x_api_key).strip():
        return str(x_api_key).strip()
    if authorization:
        auth = authorization.strip()
        if auth.lower().startswith("bearer "):
            rest = auth[7:].strip()
            if rest:
                return rest
    return None


def enforce_optional_api_key(settings: Settings, presented: str | None) -> None:
    """If require_api_key: reject missing/invalid keys (401 / 503 if misconfigured)."""
    if not settings.landed_require_api_key:
        return
    allowed = settings.landed_allowed_api_keys()
    if not allowed:
        log.error("LANDED_REQUIRE_API_KEY set but LANDED_API_KEYS is empty")
        raise HTTPException(
            status_code=503,
            detail="Server misconfigured: API keys not loaded.",
        )
    if not presented or presented not in allowed:
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key. Use header X-API-Key or Authorization: Bearer <token>.",
        )


def client_identity_for_limit(request: Request, api_key: str | None) -> str:
    """Prefer API key bucket; else best-effort client IP (set X-Forwarded-For behind one trusted proxy)."""
    if api_key:
        h = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:20]
        return f"k:{h}"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return f"ip:{forwarded.split(',')[0].strip()}"
    if request.client and request.client.host:
        return f"ip:{request.client.host}"
    return "ip:unknown"
