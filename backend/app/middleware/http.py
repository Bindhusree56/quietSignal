"""Request context middleware and structured JSON error handlers."""

from __future__ import annotations

import logging
import sqlite3
import time
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

logger = logging.getLogger("quietsignal.http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assign X-Request-ID, measure latency, and emit single-line request logs."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = str(duration_ms)
        logger.info(
            "method=%s path=%s status=%s duration_ms=%.2f request_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request_id,
        )
        return response


def _req_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", None) or request.headers.get("X-Request-ID") or "")


def _error_payload(code: str, message: str, request_id: str) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id,
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach safe, consistent JSON exception handlers to the FastAPI app."""

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = "; ".join(
            f"{'.'.join(str(loc) for loc in err['loc'])}: {err['msg']}"
            for err in exc.errors()
        )
        return JSONResponse(
            status_code=422,
            content=_error_payload("validation_error", details or "Invalid request payload.", _req_id(request)),
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(
        request: Request, exc: HTTPException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(f"http_{exc.status_code}", str(exc.detail), _req_id(request)),
        )

    @app.exception_handler(sqlite3.Error)
    async def sqlite_exception_handler(
        request: Request, exc: sqlite3.Error
    ) -> JSONResponse:
        logger.error("SQLite error request_id=%s: %s", _req_id(request), exc)
        return JSONResponse(
            status_code=500,
            content=_error_payload("database_error", "A database error occurred.", _req_id(request)),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Unhandled error request_id=%s: %s", _req_id(request), exc)
        return JSONResponse(
            status_code=500,
            content=_error_payload("internal_error", "An unexpected internal error occurred.", _req_id(request)),
        )
