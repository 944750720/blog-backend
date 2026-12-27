from datetime import UTC, datetime, timedelta
from typing import Final
from unittest.mock import AsyncMock, MagicMock

import pytest
from fakeredis import FakeAsyncRedis
from fastapi import HTTPException

from app.core.security import (
    AccessClaims,
    hash_token,
    verify_stored_password,
)
from app.models.auth_model import RefreshToken, VerificationCode
from app.models.user_model import USERNAME_UNIQUE_INDEX, User
from app.services import auth_service
from tests.support import (
    first_row,
    integrity_error,
    make_user,
    persist_on_add,
    savepoint,
)

_EMAIL: Final = "a@x.com"
_IP: Final = "203.0.113.7"
_CODE: Final = "123456"
_NOW: Final = datetime.now(UTC)
_ATTEMPTS_KEY: Final = f"rate:verify:register:{_EMAIL}"
_LOGIN_EMAIL_KEY: Final = f"rate:login:{_EMAIL}"
_LOGIN_IP_KEY: Final = f"rate:login:ip:{_IP}"
_COOLDOWN_KEY: Final = f"rate:code:{_EMAIL}"
_IP_KEY: Final = f"rate:code:ip:{_IP}"
_DAILY_KEY: Final = f"rate:code:daily:{_EMAIL}"
_JTI: Final = "j1"
_BLACKLIST_KEY: Final = f"blacklist:{_JTI}"


def _code_row(*, expires_at: datetime = _NOW + timedelta(minutes=5)) -> VerificationCode:
    return VerificationCode(
        email=_EMAIL, code_hash=hash_token(_CODE), purpose="register", expires_at=expires_at
    )


def _refresh_token(
    *, token_hash: str = "h", expires_at: datetime = _NOW + timedelta(1)
) -> RefreshToken:
    return RefreshToken(user_id=1, token_hash=token_hash, expires_at=expires_at)


@pytest.mark.parametrize(
    "preset, expected_detail",
    [
        ({}, None),
        ({_COOLDOWN_KEY: "1"}, "Please wait 60 seconds before requesting another code"),
        ({_IP_KEY: "5"}, "Too many requests from this IP, try again later"),
        ({_IP_KEY: "4", _DAILY_KEY: "9"}, None),
        ({_DAILY_KEY: "10"}, "Daily verification code limit reached for this email"),
    ],
)
async def test_send_verification_code_rate_limits(
    redis: FakeAsyncRedis,
    session: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
    preset: dict[str, str],
    expected_detail: str | None,
) -> None:
    delay = MagicMock()
    monkeypatch.setattr(auth_service.send_verification_email, "delay", delay)
    for key, value in preset.items():
        await redis.set(key, value, ex=3600)

    if expected_detail is None:
        await auth_service.send_verification_code(session, redis, _EMAIL, "register", _IP, "en")
        assert await redis.ttl(_COOLDOWN_KEY) == 60
        delay.assert_called_once()
        return
    with pytest.raises(HTTPException) as exc_info:
        await auth_service.send_verification_code(session, redis, _EMAIL, "register", _IP, "en")
    assert exc_info.value.status_code == 429
    assert exc_info.value.detail == expected_detail
    delay.assert_not_called()
    session.commit.assert_not_awaited()


async def test_send_verification_code_keeps_fixed_windows(
    redis: FakeAsyncRedis, session: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(auth_service.send_verification_email, "delay", MagicMock())
    await redis.set(_IP_KEY, "2", ex=100)
    await redis.set(_DAILY_KEY, "3", ex=1000)

    await auth_service.send_verification_code(session, redis, _EMAIL, "register", _IP, "en")

    assert await redis.get(_IP_KEY) == "3"
    assert await redis.ttl(_IP_KEY) <= 100
    assert await redis.get(_DAILY_KEY) == "4"
    assert await redis.ttl(_DAILY_KEY) <= 1000


async def test_send_verification_code_replaces_stores_hash_and_queues(
    redis: FakeAsyncRedis, session: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    delay = MagicMock()
    monkeypatch.setattr(auth_service.send_verification_email, "delay", delay)
    await redis.set(_ATTEMPTS_KEY, "5", ex=600)

    await auth_service.send_verification_code(session, redis, _EMAIL, "register", _IP, "en")

    code: str = delay.call_args.args[1]
    stored: VerificationCode = session.add.call_args.args[0]
    delay.assert_called_once_with(_EMAIL, code, "register", "en", 10)
    assert len(code) == 6 and code.isdigit()
    assert stored.code_hash == hash_token(code)
    session.exec.assert_awaited_once()
    replaced = session.exec.await_args.args[0]
    assert replaced.is_delete and replaced.table.name == VerificationCode.__tablename__
    assert replaced.compile().params == {"email_1": _EMAIL, "purpose_1": "register"}
    session.commit.assert_awaited_once()
    assert await redis.get(_IP_KEY) == "1"
    assert await redis.get(_DAILY_KEY) == "1"
    assert await redis.get(_ATTEMPTS_KEY) is None


@pytest.mark.parametrize(
    "prior_attempts, row, expected_status, expected_detail, attempts_after",
    [
        (0, _code_row(), None, None, None),
        (4, _code_row(), None, None, None),
        (0, None, 400, "Invalid verification code", "1"),
        (4, None, 400, "Invalid verification code", "5"),
        (
            0,
            _code_row(expires_at=_NOW - timedelta(1)),
            400,
            "Verification code has expired",
            "1",
        ),
        (5, _code_row(), 429, "Too many incorrect codes, request a new one", "6"),
    ],
)
async def test_register_user_checks_verification_code(
    redis: FakeAsyncRedis,
    session: AsyncMock,
    prior_attempts: int,
    row: VerificationCode | None,
    expected_status: int | None,
    expected_detail: str | None,
    attempts_after: str | None,
) -> None:
    if prior_attempts:
        await redis.set(_ATTEMPTS_KEY, prior_attempts, ex=600)
    session.exec.side_effect = [first_row(row), MagicMock()]
    session.begin_nested.return_value = savepoint()
    persist_on_add(session)

    if expected_status is None:
        auth = await auth_service.register_user(session, redis, _EMAIL, "alice", "pw", _CODE)
        user: User = session.add.call_args_list[0].args[0]
        assert auth.user is user
        assert user.is_verified is True
        assert verify_stored_password("pw", user.password_hash)
        session.delete.assert_awaited_once_with(row)
        session.commit.assert_awaited_once()
        assert await redis.get(_ATTEMPTS_KEY) is None
        return
    with pytest.raises(HTTPException) as exc_info:
        await auth_service.register_user(session, redis, _EMAIL, "alice", "pw", _CODE)

    assert (exc_info.value.status_code, exc_info.value.detail) == (expected_status, expected_detail)
    assert await redis.get(_ATTEMPTS_KEY) == attempts_after
    session.delete.assert_not_awaited()
    session.add.assert_not_called()
    session.commit.assert_not_awaited()
    if expected_status == 429:
        session.exec.assert_not_awaited()


@pytest.mark.parametrize("constraint", ["ix_users_email", USERNAME_UNIQUE_INDEX])
async def test_register_user_reports_any_conflict_with_one_message(
    redis: FakeAsyncRedis, session: AsyncMock, constraint: str
) -> None:
    session.exec.return_value = first_row(_code_row())
    session.begin_nested.return_value = savepoint(integrity_error(constraint))

    with pytest.raises(HTTPException) as exc_info:
        await auth_service.register_user(session, redis, _EMAIL, "alice", "pw", _CODE)

    assert exc_info.value.status_code == 409
    assert exc_info.value.detail == "This email or username is already registered"
    session.commit.assert_not_awaited()


@pytest.mark.parametrize(
    "user, password_matches, expected_status, expected_detail",
    [
        (None, False, 401, "Invalid email or password"),
        (make_user(), False, 401, "Invalid email or password"),
        (make_user(password_hash="h"), False, 401, "Invalid email or password"),
        (make_user(password_hash="h", is_active=False), True, 403, "Account is deactivated"),
        (make_user(password_hash="h"), True, None, None),
    ],
)
async def test_login_user_always_verifies_a_hash(
    redis: FakeAsyncRedis,
    session: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
    user: User | None,
    password_matches: bool,
    expected_status: int | None,
    expected_detail: str | None,
) -> None:
    verify = MagicMock(return_value=password_matches)
    monkeypatch.setattr(auth_service, "verify_stored_password", verify)
    session.exec.side_effect = [first_row(user), MagicMock()]

    if expected_status is None:
        auth = await auth_service.login_user(session, redis, _EMAIL, "pw", _IP)
        assert auth.user is user
    else:
        with pytest.raises(HTTPException) as exc_info:
            await auth_service.login_user(session, redis, _EMAIL, "pw", _IP)
        assert exc_info.value.status_code == expected_status
        assert exc_info.value.detail == expected_detail
    stored_hash = user.password_hash if user is not None else None
    verify.assert_called_once_with("pw", stored_hash)


@pytest.mark.parametrize(
    "preset, password_matches, expected_status, email_failures_after, ip_attempts_after",
    [
        ({}, True, None, None, "1"),
        ({_LOGIN_EMAIL_KEY: "4"}, True, None, None, "1"),
        ({}, False, 401, "1", "1"),
        ({_LOGIN_EMAIL_KEY: "4"}, False, 401, "5", "1"),
        ({_LOGIN_EMAIL_KEY: "5"}, True, 429, "6", "1"),
        ({_LOGIN_IP_KEY: "19"}, True, None, None, "20"),
        ({_LOGIN_IP_KEY: "20"}, True, 429, "1", "21"),
    ],
)
async def test_login_user_limits_attempts(
    redis: FakeAsyncRedis,
    session: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
    preset: dict[str, str],
    password_matches: bool,
    expected_status: int | None,
    email_failures_after: str | None,
    ip_attempts_after: str,
) -> None:
    for key, value in preset.items():
        await redis.set(key, value, ex=900)
    verify = MagicMock(return_value=password_matches)
    monkeypatch.setattr(auth_service, "verify_stored_password", verify)
    session.exec.side_effect = [first_row(make_user(password_hash="h")), MagicMock()]

    if expected_status is None:
        await auth_service.login_user(session, redis, _EMAIL, "pw", _IP)
    else:
        with pytest.raises(HTTPException) as exc_info:
            await auth_service.login_user(session, redis, _EMAIL, "pw", _IP)
        assert exc_info.value.status_code == expected_status
    assert await redis.get(_LOGIN_EMAIL_KEY) == email_failures_after
    assert await redis.get(_LOGIN_IP_KEY) == ip_attempts_after
    if expected_status == 429:
        verify.assert_not_called()


@pytest.mark.parametrize(
    "row, expected_detail",
    [
        (None, "Invalid refresh token"),
        (
            (_refresh_token(expires_at=_NOW - timedelta(1)), make_user()),
            "Refresh token has expired",
        ),
        ((_refresh_token(), make_user(is_active=False)), "User not found or inactive"),
        ((_refresh_token(token_hash=hash_token("old")), make_user()), None),
    ],
)
async def test_refresh_tokens(
    session: AsyncMock, row: tuple[RefreshToken, User] | None, expected_detail: str | None
) -> None:
    session.exec.side_effect = [first_row(row), MagicMock()]

    if expected_detail is None:
        assert row is not None
        auth = await auth_service.refresh_tokens(session, "old")
        new: RefreshToken = session.add.call_args.args[0]
        session.delete.assert_awaited_once_with(row[0])
        assert auth.refresh_token != "old"
        assert new.token_hash == hash_token(auth.refresh_token)
        session.commit.assert_awaited_once()
        return
    with pytest.raises(HTTPException) as exc_info:
        await auth_service.refresh_tokens(session, "raw")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == expected_detail
    session.delete.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.parametrize("seconds_left, blacklisted", [(300, True), (-5, False)])
async def test_logout_blacklists_live_tokens_and_deletes_refresh_tokens(
    redis: FakeAsyncRedis, session: AsyncMock, seconds_left: int, blacklisted: bool
) -> None:
    claims = AccessClaims(user_id=1, jti=_JTI, exp=int(_NOW.timestamp()) + seconds_left)

    await auth_service.logout(session, redis, claims)

    assert await redis.exists(_BLACKLIST_KEY) == blacklisted
    if blacklisted:
        assert 0 < await redis.ttl(_BLACKLIST_KEY) <= seconds_left
    session.exec.assert_awaited_once()
    deleted = session.exec.await_args.args[0]
    assert deleted.is_delete and deleted.table.name == RefreshToken.__tablename__
    assert deleted.compile().params == {"user_id_1": 1}
    session.commit.assert_awaited_once()


@pytest.mark.parametrize("user", [None, make_user(is_active=False)])
async def test_load_active_user_rejects_missing_or_inactive(
    session: AsyncMock, user: User | None
) -> None:
    session.get.return_value = user

    with pytest.raises(HTTPException) as exc_info:
        await auth_service.load_active_user(session, 1)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "User not found or inactive"
