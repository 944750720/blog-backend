import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final

from fastapi.concurrency import run_in_threadpool
from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings
from app.core.http_errors import (
    bad_request,
    conflict,
    forbidden,
    too_many_requests,
    unauthorized,
)
from app.core.oauth import OAuthProfile
from app.core.patterns import (
    USERNAME_MAX_LENGTH,
    USERNAME_MIN_LENGTH,
    VERIFICATION_CODE_DIGITS,
    to_username,
)
from app.core.security import (
    AccessClaims,
    InvalidAccessToken,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    hash_password,
    hash_token,
    verify_stored_password,
)
from app.models.auth_model import (
    CodePurpose,
    OAuthProvider,
    RefreshToken,
    SocialAccount,
    VerificationCode,
)
from app.models.user_model import USERNAME_UNIQUE_INDEX, User
from app.tasks.email_task import send_verification_email

_CODE_TTL: Final = timedelta(minutes=10)
_EMAIL_COOLDOWN_SECONDS: Final = 60
_IP_WINDOW_SECONDS: Final = 600
_IP_MAX_CODES: Final = 5
_DAILY_WINDOW_SECONDS: Final = 86400
_DAILY_MAX_CODES: Final = 10
_CODE_MAX_ATTEMPTS: Final = 5
_LOGIN_WINDOW_SECONDS: Final = 900
_LOGIN_MAX_FAILURES_PER_EMAIL: Final = 5
_LOGIN_MAX_ATTEMPTS_PER_IP: Final = 20
_FALLBACK_USERNAME: Final = "user"
_USERNAME_SUFFIX_DIGITS: Final = 4
_USERNAME_SUFFIX_ATTEMPTS: Final = 5


class OAuthRejectReason(StrEnum):
    """Why a provider identity was refused sign-in."""

    EMAIL_UNVERIFIED = "email_unverified"
    ACCOUNT_DISABLED = "account_disabled"


class OAuthLoginRejected(Exception):
    """Raised when a provider identity must not be signed in."""

    def __init__(self, reason: OAuthRejectReason) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class AuthSession:
    """Freshly issued credentials; the router moves the tokens into HttpOnly cookies."""

    user: User
    access_token: str
    refresh_token: str


def _random_digits(count: int) -> str:
    low = 10 ** (count - 1)
    return str(low + secrets.randbelow(9 * low))


def _persisted_id(user: User) -> int:
    if user.user_id is None:
        raise RuntimeError("User must be persisted first")
    return user.user_id


def _ensure_active(user: User | None) -> User:
    if user is None or not user.is_active:
        raise unauthorized("User not found or inactive")
    return user


def _cooldown_key(email: str) -> str:
    return f"rate:code:{email}"


def _ip_key(ip: str) -> str:
    return f"rate:code:ip:{ip}"


def _daily_key(email: str) -> str:
    return f"rate:code:daily:{email}"


def _code_attempts_key(email: str, purpose: CodePurpose) -> str:
    return f"rate:verify:{purpose}:{email}"


def _login_email_key(email: str) -> str:
    return f"rate:login:{email}"


def _login_ip_key(ip: str) -> str:
    return f"rate:login:ip:{ip}"


def _blacklist_key(jti: str) -> str:
    return f"blacklist:{jti}"


async def _count_attempts(redis: Redis, *windows: tuple[str, int]) -> list[int]:
    pipe = redis.pipeline()
    for key, window_seconds in windows:
        pipe.set(key, 0, ex=window_seconds, nx=True)
        pipe.incr(key)
    results = await pipe.execute()
    return results[1::2]


async def _find_linked_user(
    session: AsyncSession, provider: OAuthProvider, provider_user_id: str
) -> User | None:
    return (
        await session.exec(
            select(User)
            .join(SocialAccount, col(SocialAccount.user_id) == col(User.user_id))
            .where(
                SocialAccount.provider == provider,
                SocialAccount.provider_user_id == provider_user_id,
            )
        )
    ).first()


async def _find_user_by_email(session: AsyncSession, email: str) -> User | None:
    return (await session.exec(select(User).where(User.email == email))).first()


def _oauth_username_base(username: str, email: str) -> str:
    for raw in (username, email.split("@")[0]):
        candidate = to_username(raw)
        if len(candidate) >= USERNAME_MIN_LENGTH:
            return candidate
    return _FALLBACK_USERNAME


def _username_candidates(base: str) -> Iterator[str]:
    yield base
    stem = base[: USERNAME_MAX_LENGTH - 1 - _USERNAME_SUFFIX_DIGITS]
    for _ in range(_USERNAME_SUFFIX_ATTEMPTS):
        yield f"{stem}_{_random_digits(_USERNAME_SUFFIX_DIGITS)}"


async def _create_oauth_user(session: AsyncSession, profile: OAuthProfile, email: str) -> User:
    base = _oauth_username_base(profile.username, email)
    for username in _username_candidates(base):
        user = User(
            email=email,
            username=username,
            avatar_url=profile.avatar_url,
            is_verified=True,
        )
        if await _insert_unless_username_taken(session, user):
            return user
    raise RuntimeError(f"No free username derived from {base!r}")


async def _insert_unless_username_taken(session: AsyncSession, user: User) -> bool:
    try:
        await _insert_in_savepoint(session, user)
    except IntegrityError as exc:
        if USERNAME_UNIQUE_INDEX not in str(exc):
            raise
        return False
    return True


async def _insert_in_savepoint(session: AsyncSession, user: User) -> None:
    async with session.begin_nested():
        session.add(user)


async def _issue_session(session: AsyncSession, user: User) -> AuthSession:
    """Mint an access token and a persisted refresh token for the user.

    Args:
        session: Database session; committed once the refresh token is stored.
        user: Persisted user to sign in.

    Returns:
        The signed-in user with the new access and refresh tokens.
    """
    user_id = _persisted_id(user)
    now = datetime.now(UTC)
    refresh = create_refresh_token()
    await session.exec(
        delete(RefreshToken).where(
            col(RefreshToken.user_id) == user_id, col(RefreshToken.expires_at) < now
        )
    )
    session.add(
        RefreshToken(
            user_id=user_id,
            token_hash=refresh.token_hash,
            expires_at=now + settings.auth.REFRESH_TOKEN_TTL,
        )
    )
    await session.commit()
    return AuthSession(
        user=user,
        access_token=create_access_token(user_id),
        refresh_token=refresh.raw,
    )


async def _claim_code_slot(redis: Redis, email: str, ip: str) -> None:
    """Atomically claim one code send; raise 429 when cooling down or over the IP / daily quota.

    Every claim counts against both fixed windows, including claims that end up rejected.

    Args:
        redis: Redis client holding the rate-limit counters.
        email: Address the code will be sent to.
        ip: Client IP the request came from.
    """
    if not await redis.set(_cooldown_key(email), "1", ex=_EMAIL_COOLDOWN_SECONDS, nx=True):
        raise too_many_requests(
            f"Please wait {_EMAIL_COOLDOWN_SECONDS} seconds before requesting another code"
        )
    ip_count, daily_count = await _count_attempts(
        redis,
        (_ip_key(ip), _IP_WINDOW_SECONDS),
        (_daily_key(email), _DAILY_WINDOW_SECONDS),
    )
    if ip_count > _IP_MAX_CODES:
        raise too_many_requests("Too many requests from this IP, try again later")
    if daily_count > _DAILY_MAX_CODES:
        raise too_many_requests("Daily verification code limit reached for this email")


async def _verify_code(
    session: AsyncSession, redis: Redis, email: str, code: str, purpose: CodePurpose
) -> None:
    """Consume the matching unexpired code, else 400; 429 once the code's attempts are used up.

    Every attempt counts until one succeeds; a newly sent code starts a fresh allowance.

    Args:
        session: Database session; flushed but not committed.
        redis: Redis client holding the attempt counter.
        email: Address the code was sent to.
        code: Plaintext code the user entered.
        purpose: What the code must have been issued for.
    """
    attempts_key = _code_attempts_key(email, purpose)
    (attempts,) = await _count_attempts(redis, (attempts_key, int(_CODE_TTL.total_seconds())))
    if attempts > _CODE_MAX_ATTEMPTS:
        raise too_many_requests("Too many incorrect codes, request a new one")
    record = (
        await session.exec(
            select(VerificationCode).where(
                VerificationCode.email == email,
                VerificationCode.purpose == purpose,
                VerificationCode.code_hash == hash_token(code),
            )
        )
    ).first()
    if record is None:
        raise bad_request("Invalid verification code")
    if record.expires_at < datetime.now(UTC):
        raise bad_request("Verification code has expired")
    await session.delete(record)
    await session.flush()
    await redis.delete(attempts_key)


async def _resolve_oauth_user(
    session: AsyncSession, provider: OAuthProvider, profile: OAuthProfile
) -> User:
    """Find or create the local user for a provider identity, linking by verified email only.

    Args:
        session: Database session; flushed but not committed.
        provider: Registered provider name.
        profile: Identity returned by fetch_oauth_profile.

    Returns:
        The linked or newly created user.
    """
    linked = await _find_linked_user(session, provider, profile.provider_user_id)
    if linked is not None:
        if not linked.is_active:
            raise OAuthLoginRejected(OAuthRejectReason.ACCOUNT_DISABLED)
        return linked

    if profile.verified_email is None:
        raise OAuthLoginRejected(OAuthRejectReason.EMAIL_UNVERIFIED)
    email = profile.verified_email

    user = await _find_user_by_email(session, email)
    if user is None:
        user = await _create_oauth_user(session, profile, email)
    elif not user.is_active:
        raise OAuthLoginRejected(OAuthRejectReason.ACCOUNT_DISABLED)

    session.add(
        SocialAccount(
            user_id=_persisted_id(user),
            provider=provider,
            provider_user_id=profile.provider_user_id,
        )
    )
    await session.flush()
    return user


async def authenticate_access_token(redis: Redis, token: str) -> AccessClaims:
    """Validate an access token and reject it when it has been revoked.

    Args:
        redis: Redis client holding the token blacklist.
        token: Raw access JWT sent by the client.

    Returns:
        The validated claims; raises 401 when the token is invalid or revoked.
    """
    try:
        claims = decode_access_token(token)
    except InvalidAccessToken as exc:
        raise unauthorized("Invalid or expired token") from exc
    if await redis.exists(_blacklist_key(claims.jti)):
        raise unauthorized("Token has been revoked")
    return claims


async def load_active_user(session: AsyncSession, user_id: int) -> User:
    """Fetch the active user by id.

    Args:
        session: Database session.
        user_id: Id of the user to load.

    Returns:
        The user; raises 401 when they do not exist or are deactivated.
    """
    return _ensure_active(await session.get(User, user_id))


async def send_verification_code(
    session: AsyncSession,
    redis: Redis,
    email: str,
    purpose: CodePurpose,
    ip: str,
    language: str,
) -> None:
    """Rate-limit, replace any earlier code for the purpose, and queue the delivery email.

    Args:
        session: Database session; committed once the new code is stored.
        redis: Redis client holding the rate-limit counters.
        email: Recipient address.
        purpose: What the code is for.
        ip: Client IP, counted against the per-IP quota.
        language: Language of the email template.
    """
    await _claim_code_slot(redis, email, ip)

    code = _random_digits(VERIFICATION_CODE_DIGITS)
    await session.exec(
        delete(VerificationCode).where(
            col(VerificationCode.email) == email, col(VerificationCode.purpose) == purpose
        )
    )
    session.add(
        VerificationCode(
            email=email,
            code_hash=hash_token(code),
            purpose=purpose,
            expires_at=datetime.now(UTC) + _CODE_TTL,
        )
    )
    await session.commit()
    await redis.delete(_code_attempts_key(email, purpose))
    await run_in_threadpool(
        send_verification_email.delay,
        email,
        code,
        purpose,
        language,
        _CODE_TTL // timedelta(minutes=1),
    )


async def register_user(
    session: AsyncSession,
    redis: Redis,
    email: str,
    username: str,
    password: str,
    code: str,
) -> AuthSession:
    """Consume the register code, create a verified user, and issue their first session.

    Args:
        session: Database session; committed when the session is issued.
        redis: Redis client holding the code attempt counter.
        email: Email of the new account.
        username: Username of the new account.
        password: Plaintext password; only its hash is stored.
        code: Register verification code sent to `email`.

    Returns:
        Fresh credentials for the new user.
    """
    await _verify_code(session, redis, email, code, "register")

    user = User(
        email=email,
        username=username,
        password_hash=await run_in_threadpool(hash_password, password),
        is_verified=True,
    )
    try:
        await _insert_in_savepoint(session, user)
    except IntegrityError as exc:
        raise conflict("This email or username is already registered") from exc

    return await _issue_session(session, user)


async def login_user(
    session: AsyncSession, redis: Redis, email: str, password: str, ip: str
) -> AuthSession:
    """Check email and password, reject deactivated accounts, and issue a session.

    Failures count per email, cleared on success; every attempt counts per IP. Over either
    limit the request gets 429.

    Args:
        session: Database session; committed when the session is issued.
        redis: Redis client holding the failure counters.
        email: Account email.
        password: Plaintext password to check.
        ip: Client IP, counted against the per-IP attempt limit.

    Returns:
        Fresh credentials for the user.
    """
    email_key = _login_email_key(email)
    email_failures, ip_attempts = await _count_attempts(
        redis,
        (email_key, _LOGIN_WINDOW_SECONDS),
        (_login_ip_key(ip), _LOGIN_WINDOW_SECONDS),
    )
    if email_failures > _LOGIN_MAX_FAILURES_PER_EMAIL or ip_attempts > _LOGIN_MAX_ATTEMPTS_PER_IP:
        raise too_many_requests("Too many failed login attempts, try again later")

    user = await _find_user_by_email(session, email)
    stored_hash = user.password_hash if user is not None else None
    matches = await run_in_threadpool(verify_stored_password, password, stored_hash)
    if user is None or not matches:
        raise unauthorized("Invalid email or password")
    await redis.delete(email_key)
    if not user.is_active:
        raise forbidden("Account is deactivated")
    return await _issue_session(session, user)


async def refresh_tokens(session: AsyncSession, raw_refresh_token: str) -> AuthSession:
    """Rotate a valid refresh token: delete it and issue a new session.

    Args:
        session: Database session; committed when the new session is issued.
        raw_refresh_token: Raw token from the refresh cookie.

    Returns:
        Fresh credentials; raises 401 when the token is unknown or expired or the user is inactive.
    """
    row = (
        await session.exec(
            select(RefreshToken, User)
            .join(User, col(User.user_id) == col(RefreshToken.user_id))
            .where(RefreshToken.token_hash == hash_token(raw_refresh_token))
        )
    ).first()
    if row is None:
        raise unauthorized("Invalid refresh token")
    rt, user = row
    if rt.expires_at < datetime.now(UTC):
        raise unauthorized("Refresh token has expired")
    _ensure_active(user)

    await session.delete(rt)
    return await _issue_session(session, user)


async def logout(
    session: AsyncSession,
    redis: Redis,
    claims: AccessClaims,
) -> None:
    """Blacklist the access token until it expires and delete all of the user's refresh tokens.

    Args:
        session: Database session; committed once the refresh tokens are deleted.
        redis: Redis client holding the blacklist.
        claims: Claims of the access token to revoke.
    """
    await redis.set(_blacklist_key(claims.jti), "1", exat=claims.exp)
    await session.exec(delete(RefreshToken).where(col(RefreshToken.user_id) == claims.user_id))
    await session.commit()


async def oauth_sign_in(
    session: AsyncSession, provider: OAuthProvider, profile: OAuthProfile
) -> AuthSession:
    """Sign in the local user behind a provider identity.

    Args:
        session: Database session; committed when the session is issued.
        provider: Registered provider name.
        profile: Identity returned by fetch_oauth_profile.

    Returns:
        Fresh credentials; raises OAuthLoginRejected when the identity must not sign in.
    """
    user = await _resolve_oauth_user(session, provider, profile)
    return await _issue_session(session, user)
