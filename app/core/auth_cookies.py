"""HttpOnly cookie transport for the access and refresh tokens."""

from typing import Final, TypedDict

from fastapi import Response

from app.core.config import settings

ACCESS_COOKIE: Final = "access_token"
REFRESH_COOKIE: Final = "refresh_token"
_ACCESS_COOKIE_PATH: Final = "/"


class _CookieAttrs(TypedDict):
    path: str
    domain: str | None
    secure: bool
    httponly: bool


def _cookie_attrs(path: str) -> _CookieAttrs:
    return {
        "path": path,
        "domain": settings.auth.AUTH_COOKIE_DOMAIN,
        "secure": settings.auth.AUTH_COOKIE_SECURE,
        "httponly": True,
    }


def set_auth_cookies(
    response: Response, access_token: str, refresh_token: str, *, refresh_path: str
) -> None:
    """Attach both tokens as HttpOnly cookies, scoping the refresh cookie to `refresh_path`.

    Args:
        response: The response the cookies are set on.
        access_token: Signed access JWT.
        refresh_token: Raw opaque refresh token.
        refresh_path: URL path the refresh cookie is scoped to.
    """
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        max_age=settings.jwt.ACCESS_TOKEN_TTL_SECONDS,
        samesite="lax",
        **_cookie_attrs(_ACCESS_COOKIE_PATH),
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        max_age=settings.auth.REFRESH_TOKEN_TTL_SECONDS,
        samesite="strict",
        **_cookie_attrs(refresh_path),
    )


def clear_auth_cookies(response: Response, *, refresh_path: str) -> None:
    """Expire both auth cookies.

    Args:
        response: The response the expiring cookies are set on.
        refresh_path: Path the refresh cookie was set with; must match to delete it.
    """
    response.delete_cookie(ACCESS_COOKIE, **_cookie_attrs(_ACCESS_COOKIE_PATH))
    response.delete_cookie(REFRESH_COOKIE, **_cookie_attrs(refresh_path))
