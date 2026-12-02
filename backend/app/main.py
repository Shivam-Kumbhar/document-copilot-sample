"""FastAPI application entry point."""

import time
import uuid

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.base import RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.api.v1.router import router as v1_router
from app.config import settings
from app.logging import configure_logging

configure_logging()

app = FastAPI(
    title="Document Copilot API",
    version="0.1.0",
    debug=settings.app_env == "development",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(v1_router)


@app.exception_handler(SQLAlchemyError)
async def database_error(_request: Request, _error: SQLAlchemyError) -> JSONResponse:
    """Return a useful status without exposing database error details."""
    return JSONResponse(
        status_code=503,
        content={"detail": "The database is unavailable."},
    )


@app.middleware("http")
async def log_requests(
    request: Request,
    call_next: RequestResponseEndpoint,
) -> Response:
    """Attach a request ID and log request completion."""
    request_id = str(uuid.uuid4())
    logger = structlog.get_logger().bind(request_id=request_id)
    started_at = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "request_failed",
            method=request.method,
            path=request.url.path,
        )
        raise

    logger.info(
        "request_completed",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=round((time.perf_counter() - started_at) * 1000, 2),
    )
    response.headers["X-Request-ID"] = request_id
    return response
