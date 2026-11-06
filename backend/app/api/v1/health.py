"""Health check endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/health", tags=["health"])


class HealthResponse(BaseModel):
    """Liveness response for the API service."""

    status: str


@router.get("", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return the service liveness status."""
    return HealthResponse(status="ok")
