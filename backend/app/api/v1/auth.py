"""Authentication endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.auth.dependencies import CurrentUser

router = APIRouter(prefix="/auth", tags=["auth"])


class AuthenticatedUserResponse(BaseModel):
    """Public authenticated-user response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str | None = None


@router.get("/me", response_model=AuthenticatedUserResponse)
async def get_current_user(current_user: CurrentUser) -> AuthenticatedUserResponse:
    """Return the authenticated user's identity."""
    return AuthenticatedUserResponse(
        id=str(current_user.id),
        email=current_user.email,
    )
