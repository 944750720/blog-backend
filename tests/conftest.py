import os
from collections.abc import AsyncIterator
from typing import Final
from unittest.mock import AsyncMock

import httpx
import pytest
from fakeredis import FakeAsyncRedis
from sqlmodel.ext.asyncio.session import AsyncSession

_TEST_ENV: Final = {
    "ENV": "test",
    "JWT_SECRET": "test-jwt-secret-that-is-at-least-32-chars",
    "SESSION_SECRET": "test-session-secret-at-least-32-chars",
    "SMTP_USER": "test@example.com",
    "SMTP_PASSWORD": "test-smtp-password",
    "SMTP_FROM": "noreply@example.com",
    "GITHUB_CLIENT_ID": "test-github-id",
    "GITHUB_CLIENT_SECRET": "test-github-secret",
    "GOOGLE_CLIENT_ID": "test-google-id",
    "GOOGLE_CLIENT_SECRET": "test-google-secret",
}
for key, value in _TEST_ENV.items():
    os.environ.setdefault(key, value)


@pytest.fixture
async def redis() -> AsyncIterator[FakeAsyncRedis]:
    client = FakeAsyncRedis(decode_responses=True)
    yield client
    await client.aclose()


@pytest.fixture
def session() -> AsyncMock:
    return AsyncMock(spec=AsyncSession)


@pytest.fixture
async def api_client(
    session: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    from app.core.db import get_session
    from app.main import app

    monkeypatch.setitem(app.dependency_overrides, get_session, lambda: session)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
