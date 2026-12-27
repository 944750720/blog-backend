import time
from collections.abc import Callable
from typing import Final
from unittest.mock import patch

import httpx
import pytest
from argon2 import PasswordHasher
from fakeredis import FakeAsyncRedis
from fastapi import HTTPException
from joserfc import jwt
from joserfc.jwk import OctKey

from app.core.config import settings
from app.core.security import (
    InvalidAccessToken,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_stored_password,
)
from app.router.v1.deps import get_access_claims

_VALID_CLAIMS: Final = {"sub": "1", "jti": "j", "exp": int(time.time()) + 3600}


def _signed(claims: dict[str, str | int], alg: str = settings.jwt.JWT_ALGORITHM) -> str:
    return jwt.encode(
        {"alg": alg}, claims, OctKey.import_key(settings.jwt.JWT_SECRET), algorithms=[alg]
    )


@pytest.mark.parametrize(
    "token",
    [
        "",
        "not-a-jwt",
        "a.b.c",
        _signed(_VALID_CLAIMS, alg="HS512"),
        _signed(_VALID_CLAIMS | {"exp": int(time.time()) - 3600}),
        *(
            _signed({name: value for name, value in _VALID_CLAIMS.items() if name != missing})
            for missing in ("sub", "jti", "exp")
        ),
    ],
)
def test_decode_access_token_rejects_invalid_tokens(token: str) -> None:
    with pytest.raises(InvalidAccessToken):
        decode_access_token(token)


def test_decode_access_token_round_trips() -> None:
    claims = decode_access_token(create_access_token(7))
    assert claims.user_id == 7
    assert claims.exp > time.time()


@pytest.mark.parametrize(
    "make_token, revoke, expected_detail, expected_user_id",
    [
        (lambda: "x.y.z", False, "Invalid or expired token", None),
        (lambda: create_access_token(1), True, "Token has been revoked", None),
        (lambda: create_access_token(3), False, None, 3),
    ],
)
async def test_get_access_claims(
    redis: FakeAsyncRedis,
    make_token: Callable[[], str],
    revoke: bool,
    expected_detail: str | None,
    expected_user_id: int | None,
) -> None:
    token = make_token()
    if revoke:
        await redis.set(f"blacklist:{decode_access_token(token).jti}", "1")

    if expected_detail is None:
        claims = await get_access_claims(token=token, redis=redis)
        assert claims.user_id == expected_user_id
        return
    with pytest.raises(HTTPException) as exc_info:
        await get_access_claims(token=token, redis=redis)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == expected_detail


@pytest.mark.parametrize(
    "method, path", [("GET", "/api/v1/auth/me"), ("POST", "/api/v1/auth/refresh")]
)
async def test_cookie_routes_reject_missing_cookie(
    api_client: httpx.AsyncClient, method: str, path: str
) -> None:
    response = await api_client.request(method, path)

    assert response.status_code == 401


@pytest.mark.parametrize(
    "plain, stored_plain, expected",
    [
        ("pw", "pw", True),
        ("pw", "other", False),
        ("pw", None, False),
        ("", None, False),
    ],
)
def test_verify_stored_password_always_pays_one_verify(
    plain: str, stored_plain: str | None, expected: bool
) -> None:
    hashed = hash_password(stored_plain) if stored_plain is not None else None

    with patch.object(
        PasswordHasher, "verify", autospec=True, side_effect=PasswordHasher.verify
    ) as spy:
        assert verify_stored_password(plain, hashed) is expected
    spy.assert_called_once()
