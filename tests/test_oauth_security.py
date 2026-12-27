import re
from collections.abc import Iterator
from typing import Any, Final
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from authlib.integrations.starlette_client import OAuthError
from sqlalchemy.exc import IntegrityError

from app.core import oauth
from app.models.auth_model import OAuthProvider, SocialAccount
from app.models.user_model import USERNAME_UNIQUE_INDEX, User
from app.router.v1 import auth_router
from app.router.v1.auth_router import oauth_callback, oauth_login
from app.services import auth_service
from app.services.auth_service import OAuthLoginRejected, OAuthRejectReason
from tests.support import (
    first_row,
    integrity_error,
    make_profile,
    make_user,
    persist_on_add,
    savepoint,
)

_GITHUB_USER: Final[dict[str, Any]] = {"id": 42, "login": "octo", "avatar_url": None}
_GITHUB_EMAILS: Final = [{"email": "main@x.com", "primary": True, "verified": True}]
_TOKEN: Final = {"access_token": "t"}
_CONNECT_ERROR: Final = httpx.ConnectError("unreachable")


@pytest.fixture(autouse=True)
def _fresh_oauth_registry() -> Iterator[None]:
    yield
    oauth._get_oauth.cache_clear()


def _new_identity(session: AsyncMock) -> None:
    session.exec.side_effect = [first_row(None), first_row(None), MagicMock()]
    persist_on_add(session)


def _github_response(status: int, body: object) -> httpx.Response:
    return httpx.Response(
        status, json=body, request=httpx.Request("GET", "https://api.github.com/")
    )


def _github_statuses(user_status: int, emails_status: int) -> AsyncMock:
    error_body = {"message": "error"}
    responses = {
        "user": _github_response(user_status, _GITHUB_USER if user_status < 400 else error_body),
        "user/emails": _github_response(
            emails_status, _GITHUB_EMAILS if emails_status < 400 else error_body
        ),
    }
    return AsyncMock(side_effect=lambda path, token: responses[path])


@pytest.mark.parametrize(
    "emails, expected_email",
    [
        (
            [
                {"email": "alt@x.com", "primary": False, "verified": True},
                {"email": "main@x.com", "primary": True, "verified": True},
            ],
            "main@x.com",
        ),
        (
            [
                {"email": "victim@x.com", "primary": True, "verified": False},
                {"email": "alt@x.com", "primary": False, "verified": True},
            ],
            "alt@x.com",
        ),
        ([{"email": "victim@x.com", "primary": True, "verified": False}], None),
        ([{"email": "Main@X.COM", "primary": True, "verified": True}], "main@x.com"),
        ([], None),
    ],
)
def test_github_profile_only_trusts_verified_email(
    emails: list[dict[str, Any]], expected_email: str | None
) -> None:
    assert oauth._github_profile(_GITHUB_USER, emails).verified_email == expected_email


@pytest.mark.parametrize(
    "email, email_verified, expected_email",
    [
        ("a@x.com", True, "a@x.com"),
        ("A@X.com", True, "a@x.com"),
        ("a@x.com", False, None),
        ("a@x.com", None, None),
        ("a@x.com", "true", None),
    ],
)
def test_google_profile_requires_boolean_email_verified(
    email: str, email_verified: object, expected_email: str | None
) -> None:
    userinfo = {"sub": "1", "email": email, "email_verified": email_verified}
    assert oauth._google_profile(userinfo).verified_email == expected_email


@pytest.mark.parametrize(
    "linked_user, verified_email, email_user, expected_reason",
    [
        (make_user(), "victim@x.com", None, None),
        (make_user(is_active=False), "victim@x.com", None, OAuthRejectReason.ACCOUNT_DISABLED),
        (None, None, None, OAuthRejectReason.EMAIL_UNVERIFIED),
        (None, "victim@x.com", make_user(is_active=False), OAuthRejectReason.ACCOUNT_DISABLED),
        (None, "victim@x.com", make_user(), None),
    ],
)
async def test_oauth_sign_in_links_only_verified_active_accounts(
    session: AsyncMock,
    linked_user: User | None,
    verified_email: str | None,
    email_user: User | None,
    expected_reason: OAuthRejectReason | None,
) -> None:
    session.exec.side_effect = [first_row(linked_user), first_row(email_user), MagicMock()]
    profile = make_profile(verified_email=verified_email, username="attacker")

    if expected_reason is not None:
        with pytest.raises(OAuthLoginRejected) as exc_info:
            await auth_service.oauth_sign_in(session, "github", profile)
        assert exc_info.value.reason is expected_reason
        session.add.assert_not_called()
        session.commit.assert_not_awaited()
        return

    auth = await auth_service.oauth_sign_in(session, "github", profile)

    links = [
        (c.args[0].user_id, c.args[0].provider, c.args[0].provider_user_id)
        for c in session.add.call_args_list
        if isinstance(c.args[0], SocialAccount)
    ]
    session.commit.assert_awaited_once()
    if linked_user is not None:
        assert auth.user is linked_user
        assert links == []
        return
    assert auth.user is email_user
    assert links == [(1, "github", "1")]


@pytest.mark.parametrize(
    "username, email, expected",
    [
        ("octo", "a@x.com", "octo"),
        ("李雷", "li.lei@x.com", "li_lei"),
        ("a", "bob@x.com", "bob"),
        ("李", "李@x.com", "user"),
    ],
)
async def test_oauth_sign_in_derives_username_for_new_accounts(
    session: AsyncMock, username: str, email: str, expected: str
) -> None:
    _new_identity(session)
    session.begin_nested.return_value = savepoint()

    auth = await auth_service.oauth_sign_in(
        session, "github", make_profile(verified_email=email, username=username)
    )

    user = auth.user
    assert (user.email, user.username, user.is_verified) == (email, expected, True)


@pytest.mark.parametrize(
    "conflicts, expected_username",
    [(0, "octo"), (1, r"octo_\d{4}"), (5, r"octo_\d{4}"), (6, None)],
)
async def test_oauth_sign_in_retries_taken_usernames(
    session: AsyncMock, conflicts: int, expected_username: str | None
) -> None:
    _new_identity(session)
    session.begin_nested.side_effect = [
        savepoint(integrity_error(USERNAME_UNIQUE_INDEX) if i < conflicts else None)
        for i in range(conflicts + 1)
    ]

    if expected_username is None:
        with pytest.raises(RuntimeError, match="octo"):
            await auth_service.oauth_sign_in(session, "github", make_profile())
        return
    auth = await auth_service.oauth_sign_in(session, "github", make_profile())

    assert re.fullmatch(expected_username, auth.user.username)


async def test_oauth_sign_in_does_not_retry_other_conflicts(session: AsyncMock) -> None:
    _new_identity(session)
    session.begin_nested.return_value = savepoint(integrity_error("ix_users_email"))

    with pytest.raises(IntegrityError):
        await auth_service.oauth_sign_in(session, "github", make_profile())

    session.begin_nested.assert_called_once()


@pytest.mark.parametrize("provider", ["github", "google"])
def test_oauth_registry_has_provider(provider: OAuthProvider) -> None:
    assert oauth._get_oauth_client(provider).name == provider


@pytest.mark.parametrize("step", ["login", "callback"])
@pytest.mark.parametrize("provider", ["unknown", "GitHub"])
async def test_oauth_routes_reject_unregistered_provider(
    api_client: httpx.AsyncClient, provider: str, step: str
) -> None:
    response = await api_client.get(f"/api/v1/auth/{provider}/{step}")

    assert response.status_code == 422


@pytest.mark.parametrize(
    "authorize, get",
    [
        (AsyncMock(return_value=_TOKEN), _github_statuses(401, 200)),
        (AsyncMock(return_value=_TOKEN), _github_statuses(200, 403)),
        (AsyncMock(return_value=_TOKEN), AsyncMock(side_effect=_CONNECT_ERROR)),
        (AsyncMock(side_effect=OAuthError(error="access_denied")), AsyncMock()),
        (AsyncMock(side_effect=_CONNECT_ERROR), AsyncMock()),
    ],
)
async def test_oauth_callback_redirects_provider_failures(
    session: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
    authorize: AsyncMock,
    get: AsyncMock,
) -> None:
    client = oauth._get_oauth_client("github")
    monkeypatch.setattr(client, "authorize_access_token", authorize)
    monkeypatch.setattr(client, "get", get)

    redirect = await oauth_callback("github", MagicMock(), session)

    assert redirect.headers["location"].endswith("#error=provider_error")
    session.exec.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.parametrize("reason", list(OAuthRejectReason))
async def test_oauth_callback_redirects_rejected_sign_in(
    session: AsyncMock, monkeypatch: pytest.MonkeyPatch, reason: OAuthRejectReason
) -> None:
    monkeypatch.setattr(auth_router, "fetch_oauth_profile", AsyncMock(return_value=make_profile()))
    monkeypatch.setattr(
        auth_service, "oauth_sign_in", AsyncMock(side_effect=OAuthLoginRejected(reason))
    )

    redirect = await oauth_callback("github", MagicMock(), session)

    assert redirect.headers["location"].endswith(f"#error={reason.value}")


@pytest.mark.parametrize(
    "authorize_redirect",
    [
        AsyncMock(side_effect=OAuthError(error="server_error")),
        AsyncMock(side_effect=_CONNECT_ERROR),
    ],
)
async def test_oauth_login_redirects_provider_failures(
    monkeypatch: pytest.MonkeyPatch, authorize_redirect: AsyncMock
) -> None:
    client = oauth._get_oauth_client("google")
    monkeypatch.setattr(client, "authorize_redirect", authorize_redirect)
    request = MagicMock()
    request.url_for.return_value = "http://test/api/v1/auth/google/callback"

    redirect = await oauth_login("google", request)

    assert redirect.headers["location"].endswith("#error=provider_error")


@pytest.mark.parametrize(
    "provider, token_data, get, expected",
    [
        ("github", _TOKEN, _github_statuses(200, 200), ("42", "main@x.com")),
        (
            "google",
            {"userinfo": {"sub": "7", "email": "A@x.com", "email_verified": True}},
            AsyncMock(),
            ("7", "a@x.com"),
        ),
    ],
)
async def test_fetch_oauth_profile_resolves_identity(
    monkeypatch: pytest.MonkeyPatch,
    provider: OAuthProvider,
    token_data: dict[str, Any],
    get: AsyncMock,
    expected: tuple[str, str],
) -> None:
    client = oauth._get_oauth_client(provider)
    monkeypatch.setattr(client, "authorize_access_token", AsyncMock(return_value=token_data))
    monkeypatch.setattr(client, "get", get)

    profile = await oauth.fetch_oauth_profile(provider, MagicMock())

    assert (profile.provider_user_id, profile.verified_email) == expected
