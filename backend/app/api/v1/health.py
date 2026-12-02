"""Health check endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db

router = APIRouter(prefix="/health", tags=["health"])


class HealthResponse(BaseModel):
    """Liveness response for the API service."""

    status: str


@router.get("", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return the service liveness status."""
    return HealthResponse(status="ok")


@router.get("/ready", response_model=HealthResponse)
async def readiness_check(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> HealthResponse:
    """Report readiness only when the database answers a minimal query."""
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable.",
        ) from exc
    return HealthResponse(status="ok")
