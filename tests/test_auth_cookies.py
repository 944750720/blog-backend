from http.cookies import Morsel, SimpleCookie
from typing import Final

import pytest
from fastapi import Response

from app.core.auth_cookies import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    clear_auth_cookies,
    set_auth_cookies,
)
from app.core.config import settings

_REFRESH_PATH: Final = "/api/v1/auth/refresh"


def _set_cookies(response: Response) -> dict[str, Morsel[str]]:
    jar: SimpleCookie = SimpleCookie()
    for header in response.headers.getlist("set-cookie"):
        jar.load(header)
    return dict(jar)


@pytest.mark.parametrize(
    "name, samesite, path",
    [
        (ACCESS_COOKIE, "lax", "/"),
        (REFRESH_COOKIE, "strict", _REFRESH_PATH),
    ],
)
def test_auth_cookies_are_httponly_and_scoped(
    name: str, samesite: str, path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings.auth, "AUTH_COOKIE_SECURE", True)
    response = Response()
    set_auth_cookies(response, "acc", "ref", refresh_path=_REFRESH_PATH)
    cookie = _set_cookies(response)[name]

    assert cookie["httponly"]
    assert cookie["secure"]
    assert cookie["samesite"].lower() == samesite
    assert cookie["path"] == path


@pytest.mark.parametrize(
    "name, path",
    [
        (ACCESS_COOKIE, "/"),
        (REFRESH_COOKIE, _REFRESH_PATH),
    ],
)
def test_clear_auth_cookies_matches_original_paths(name: str, path: str) -> None:
    response = Response()
    clear_auth_cookies(response, refresh_path=_REFRESH_PATH)
    cookie = _set_cookies(response)[name]

    assert cookie["max-age"] == "0"
    assert cookie["path"] == path
