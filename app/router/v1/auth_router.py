from typing import Final
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse
from loguru import logger
from redis.asyncio import Redis
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.auth_cookies import clear_auth_cookies, set_auth_cookies
from app.core.config import settings
from app.core.db import get_session
from app.core.oauth import OAuthProviderError, fetch_oauth_profile, start_oauth_redirect
from app.core.redis import get_redis
from app.core.security import AccessClaims
from app.models.auth_model import OAuthProvider
from app.models.user_model import User
from app.router.v1.deps import (
    get_access_claims,
    get_current_user,
    get_language,
    refresh_cookie,
)
from app.schemas.auth_schema import (
    AuthResponse,
    LoginRequest,
    MessageResponse,
    OAuthCallbackError,
    RegisterRequest,
    SendCodeRequest,
    UserResponse,
)
from app.services import auth_service

router: Final = APIRouter(prefix="/auth", tags=["auth"])
_REFRESH_ROUTE: Final = "/refresh"
_REFRESH_COOKIE_PATH: Final = f"{settings.app.API_V1_PREFIX}{router.prefix}{_REFRESH_ROUTE}"


def _client_ip(request: Request) -> str:
    """Caller IP as resolved by uvicorn, which honours proxy headers only from trusted hops.

    Args:
        request: The incoming request.

    Returns:
        The client host; raises RuntimeError when the ASGI scope has none.
    """
    if request.client is None:
        raise RuntimeError("ASGI scope has no client address")
    return request.client.host


def _set_session_cookies(response: Response, auth: auth_service.AuthSession) -> None:
    set_auth_cookies(
        response, auth.access_token, auth.refresh_token, refresh_path=_REFRESH_COOKIE_PATH
    )


def _start_session(response: Response, auth: auth_service.AuthSession) -> AuthResponse:
    _set_session_cookies(response, auth)
    return AuthResponse(
        user=UserResponse.model_validate(auth.user),
        expires_in=settings.jwt.ACCESS_TOKEN_TTL_SECONDS,
    )


def _frontend_redirect(
    error: OAuthCallbackError | None = None,
) -> RedirectResponse:
    url = settings.oauth.FRONTEND_OAUTH_CALLBACK_URL
    if error is not None:
        url = f"{url}#{urlencode({'error': error})}"
    return RedirectResponse(url, status_code=status.HTTP_302_FOUND)


def _callback_error(reason: auth_service.OAuthRejectReason) -> OAuthCallbackError:
    match reason:
        case auth_service.OAuthRejectReason.EMAIL_UNVERIFIED:
            return OAuthCallbackError.EMAIL_UNVERIFIED
        case auth_service.OAuthRejectReason.ACCOUNT_DISABLED:
            return OAuthCallbackError.ACCOUNT_DISABLED


@router.post("/send-code", response_model=MessageResponse)
async def send_code(
    body: SendCodeRequest,
    request: Request,
    language: str = Depends(get_language),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
) -> MessageResponse:
    """Email a verification code, subject to per-email and per-IP rate limits.
    \f
    Args:
        body: Target email and code purpose.
        request: Incoming request; supplies the client IP.
        language: Language negotiated from Accept-Language.
        session: Database session.
        redis: Redis client holding the rate-limit counters.

    Returns:
        Acknowledgement that the code was queued for delivery.
    """
    await auth_service.send_verification_code(
        session=session,
        redis=redis,
        email=body.email,
        purpose=body.purpose,
        ip=_client_ip(request),
        language=language,
    )
    return MessageResponse(message="Verification code sent")


@router.post("/register", response_model=AuthResponse)
async def register(
    body: RegisterRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
) -> AuthResponse:
    """Create an account from a verified code and start a cookie session.
    \f
    Args:
        body: Email, username, password and register code.
        response: Response that receives the auth cookies.
        session: Database session.
        redis: Redis client holding the code-attempt counter.

    Returns:
        The new user and the access token lifetime.
    """
    auth = await auth_service.register_user(
        session=session,
        redis=redis,
        email=body.email,
        username=body.username,
        password=body.password,
        code=body.code,
    )
    return _start_session(response, auth)


@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
) -> AuthResponse:
    """Sign in with email and password and start a cookie session.
    \f
    Args:
        body: Email and password.
        request: Incoming request; supplies the client IP.
        response: Response that receives the auth cookies.
        session: Database session.
        redis: Redis client holding the login counters.

    Returns:
        The signed-in user and the access token lifetime.
    """
    auth = await auth_service.login_user(
        session=session,
        redis=redis,
        email=body.email,
        password=body.password,
        ip=_client_ip(request),
    )
    return _start_session(response, auth)


@router.post(_REFRESH_ROUTE, response_model=AuthResponse)
async def refresh(
    response: Response,
    refresh_token: str = Depends(refresh_cookie),
    session: AsyncSession = Depends(get_session),
) -> AuthResponse:
    """Rotate the refresh cookie and issue a fresh access cookie.
    \f
    Args:
        response: Response that receives the rotated cookies.
        refresh_token: Raw refresh token read from its cookie.
        session: Database session.

    Returns:
        The user and the new access token lifetime.
    """
    auth = await auth_service.refresh_tokens(session=session, raw_refresh_token=refresh_token)
    return _start_session(response, auth)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    response: Response,
    claims: AccessClaims = Depends(get_access_claims),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
) -> MessageResponse:
    """Revoke the current access token and all refresh tokens, then clear cookies.
    \f
    Args:
        response: Response whose auth cookies are cleared.
        claims: Claims of the access token being revoked.
        session: Database session.
        redis: Redis client holding the access-token blacklist.

    Returns:
        Acknowledgement of the logout.
    """
    await auth_service.logout(
        session=session,
        redis=redis,
        claims=claims,
    )
    clear_auth_cookies(response, refresh_path=_REFRESH_COOKIE_PATH)
    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)) -> UserResponse:
    """Return the signed-in user.
    \f
    Args:
        user: The active user behind the access token.

    Returns:
        The user's public representation.
    """
    return UserResponse.model_validate(user)


@router.get("/{provider}/login", response_class=RedirectResponse)
async def oauth_login(provider: OAuthProvider, request: Request) -> RedirectResponse:
    """Redirect the browser to the provider's consent page.
    \f
    Args:
        provider: Registered provider name.
        request: Incoming request; used to build the callback URL and store OAuth state.

    Returns:
        A redirect to the provider's authorize endpoint, or to the frontend on provider failure.
    """
    redirect_uri = str(request.url_for("oauth_callback", provider=provider))
    try:
        return await start_oauth_redirect(provider, request, redirect_uri)
    except OAuthProviderError as exc:
        logger.warning("OAuth login failed for {}: {}", provider, exc)
        return _frontend_redirect(error=OAuthCallbackError.PROVIDER_ERROR)


@router.get("/{provider}/callback", response_class=RedirectResponse)
async def oauth_callback(
    provider: OAuthProvider,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> RedirectResponse:
    """Finish the provider flow, set the auth cookies, and send the browser to the frontend.
    \f
    Args:
        provider: Registered provider name.
        request: Incoming request carrying the provider's authorization response.
        session: Database session.

    Returns:
        A redirect to the frontend callback page, with an error fragment on failure.
    """
    try:
        profile = await fetch_oauth_profile(provider, request)
    except OAuthProviderError as exc:
        logger.warning("OAuth callback failed for {}: {}", provider, exc)
        return _frontend_redirect(error=OAuthCallbackError.PROVIDER_ERROR)

    try:
        auth = await auth_service.oauth_sign_in(session, provider, profile)
    except auth_service.OAuthLoginRejected as exc:
        return _frontend_redirect(error=_callback_error(exc.reason))

    redirect = _frontend_redirect()
    _set_session_cookies(redirect, auth)
    return redirect
