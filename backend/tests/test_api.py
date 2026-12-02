"""API endpoint tests."""

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.database.session import get_db
from app.main import app


def api_client(test_app: FastAPI = app) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    )


@pytest.mark.asyncio
async def test_health_check() -> None:
    """Health endpoint reports that the API is live."""
    async with api_client() as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-ID"]


@pytest.mark.asyncio
async def test_readiness_checks_database() -> None:
    session = AsyncMock()

    async def fake_db():
        yield session

    app.dependency_overrides[get_db] = fake_db
    try:
        async with api_client() as client:
            response = await client.get("/api/v1/health/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    session.execute.assert_awaited_once()
    assert str(session.execute.await_args.args[0]) == "SELECT 1"


@pytest.mark.asyncio
async def test_readiness_hides_database_failure() -> None:
    session = AsyncMock()
    session.execute.side_effect = RuntimeError("private database details")

    async def fake_db():
        yield session

    app.dependency_overrides[get_db] = fake_db
    try:
        async with api_client() as client:
            response = await client.get("/api/v1/health/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable."}


@pytest.mark.asyncio
async def test_cors_allows_both_local_vite_origins_only_in_development() -> None:
    development = Settings.model_construct(
        app_env="development", allowed_origins=["https://app.example.com"]
    )
    production = Settings.model_construct(
        app_env="production", allowed_origins=["https://app.example.com"]
    )
    assert production.cors_origins == ["https://app.example.com"]

    test_app = FastAPI()
    test_app.add_middleware(
        CORSMiddleware,
        allow_origins=development.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    async with api_client(test_app) as cors_client:
        for origin in ["http://localhost:5173", "http://127.0.0.1:5173"]:
            response = await cors_client.options(
                "/api/v1/chat/stream",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )
            assert response.status_code == 200
            assert response.headers["access-control-allow-origin"] == origin
            assert response.headers["access-control-allow-credentials"] == "true"

        rejected = await cors_client.options(
            "/api/v1/chat/stream",
            headers={
                "Origin": "https://unconfigured.example",
                "Access-Control-Request-Method": "POST",
            },
        )
    assert rejected.status_code == 400
    assert "access-control-allow-origin" not in rejected.headers


@pytest.mark.asyncio
async def test_auth_me_requires_bearer_token() -> None:
    """Protected auth endpoint rejects requests without credentials."""
    async with api_client() as client:
        response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required."
