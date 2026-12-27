import httpx
import pytest

from app.core.csrf import is_trusted_origin


@pytest.mark.parametrize(
    "origin, expected",
    [
        (None, True),
        ("http://localhost:8000", True),
        ("http://localhost:3000", True),
        ("https://evil.example", False),
        ("http://evil.localhost:3000", False),
        ("null", False),
    ],
)
def test_is_trusted_origin(origin: str | None, expected: bool) -> None:
    allowed = ["http://localhost:3000"]
    assert is_trusted_origin(origin, "http://localhost:8000", allowed) is expected


@pytest.mark.parametrize(
    "method, headers, expected_status",
    [
        ("POST", {"Origin": "https://evil.example"}, 403),
        ("POST", {"Origin": "http://test"}, 401),
        ("POST", {"Origin": "http://localhost:3000"}, 401),
        ("POST", {}, 401),
        ("GET", {"Origin": "https://evil.example"}, 405),
    ],
)
async def test_csrf_origin_middleware(
    api_client: httpx.AsyncClient, method: str, headers: dict[str, str], expected_status: int
) -> None:
    response = await api_client.request(method, "/api/v1/auth/logout", headers=headers)

    assert response.status_code == expected_status
