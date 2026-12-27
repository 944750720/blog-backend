"""Request-scoped dependencies shared by the v1 routers."""

from typing import Final

from fastapi import Depends, Header
from fastapi.security import APIKeyCookie
from redis.asyncio import Redis
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.auth_cookies import ACCESS_COOKIE, REFRESH_COOKIE
from app.core.config import settings
from app.core.db import get_session
from app.core.i18n import negotiate_language
from app.core.redis import get_redis
from app.core.security import AccessClaims
from app.models.user_model import User
from app.services import auth_service

_access_cookie: Final = APIKeyCookie(name=ACCESS_COOKIE)
refresh_cookie: Final = APIKeyCookie(name=REFRESH_COOKIE)


async def get_language(accept_language: str = Header("")) -> str:
    """Dependency: the response language negotiated from Accept-Language.

    Args:
        accept_language: Raw Accept-Language header value; empty when absent.

    Returns:
        A supported two-letter language code.
    """
    return negotiate_language(
        accept_language,
        settings.app.SUPPORTED_LANGUAGES,
        settings.app.DEFAULT_LANGUAGE,
    )


async def get_access_claims(
    token: str = Depends(_access_cookie),
    redis: Redis = Depends(get_redis),
) -> AccessClaims:
    """Dependency: validated claims of the access cookie.

    Args:
        token: Access cookie value; the scheme raises 401 when it is absent.
        redis: Redis client holding the token blacklist.

    Returns:
        The validated claims; raises 401 when the token is invalid or revoked.
    """
    return await auth_service.authenticate_access_token(redis, token)


async def get_current_user(
    claims: AccessClaims = Depends(get_access_claims),
    session: AsyncSession = Depends(get_session),
) -> User:
    """Dependency: the active user the access token belongs to.

    Args:
        claims: Validated access-token claims.
        session: Database session.

    Returns:
        The active user; raises 401 when they do not exist or are deactivated.
    """
    return await auth_service.load_active_user(session, claims.user_id)
