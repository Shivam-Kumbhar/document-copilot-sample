"""Authentication dependency tests."""

import asyncio

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from supabase_auth.errors import AuthApiError

from app.auth import dependencies


class FailingAuthClient:
    """Fake Supabase client that rejects an access token."""

    class Auth:
        async def get_user(self, jwt: str) -> None:
            raise AuthApiError("Invalid JWT", 401, None)

    auth = Auth()


def test_invalid_token_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """Invalid or expired tokens return a generic unauthorized response."""
    async def create_client(key_type: str = "service_role") -> FailingAuthClient:
        return FailingAuthClient()

    monkeypatch.setattr(dependencies, "create_supabase_client", create_client)

    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="expired-token",
    )

    async def invoke() -> None:
        await dependencies.get_current_user(credentials)

    with pytest.raises(HTTPException) as raised:
        asyncio.run(invoke())

    assert raised.value.status_code == 401
    assert raised.value.detail == "Invalid authentication token."
