import functools
import hashlib
import secrets
import time
import uuid as uuid_pkg
from dataclasses import dataclass
from typing import Final

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import OctKey
from joserfc.jwt import JWTClaimsRegistry

from app.core.config import settings


@dataclass(frozen=True, slots=True)
class AccessClaims:
    """Validated access-token claims the app relies on."""

    user_id: int
    jti: str
    exp: int


@dataclass(frozen=True, slots=True)
class RefreshTokenPair:
    """A newly minted refresh token: the raw value for the client, the hash for storage."""

    raw: str
    token_hash: str


class InvalidAccessToken(Exception):
    """Raised when an access token's signature, algorithm or registered claims are invalid."""


_ph: Final = PasswordHasher()
_claims_registry: Final = JWTClaimsRegistry(
    sub={"essential": True}, exp={"essential": True}, jti={"essential": True}
)


@functools.cache
def _get_jwt_key() -> OctKey:
    return OctKey.import_key(settings.jwt.JWT_SECRET)


def _verify_password(plain: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, plain)
    except VerifyMismatchError:
        return False


@functools.cache
def _dummy_password_hash() -> str:
    """A hash of a random secret, so a login without a stored hash still pays the verify cost.

    Returns:
        The cached Argon2 hash.
    """
    return hash_password(secrets.token_urlsafe(32))


def hash_password(plain: str) -> str:
    """Hash a plaintext password with Argon2; CPU-heavy, keep it off the event loop.

    Args:
        plain: Plaintext password.

    Returns:
        The Argon2 encoded hash.
    """
    return _ph.hash(plain)


def verify_stored_password(plain: str, hashed: str | None) -> bool:
    """Verify against a possibly missing hash, paying the same Argon2 cost either way.

    Args:
        plain: Plaintext password to check.
        hashed: Stored Argon2 hash, or None when the account has no password.

    Returns:
        True on a match; always False when there is no stored hash.
    """
    if hashed is None:
        _verify_password(plain, _dummy_password_hash())
        return False
    return _verify_password(plain, hashed)


def create_access_token(user_id: int) -> str:
    """Sign a short-lived access JWT carrying the user id and a unique jti.

    Args:
        user_id: Id stored in the `sub` claim.

    Returns:
        The encoded JWT.
    """
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + settings.jwt.ACCESS_TOKEN_TTL_SECONDS,
        "jti": uuid_pkg.uuid4().hex,
    }
    return jwt.encode({"alg": settings.jwt.JWT_ALGORITHM}, payload, _get_jwt_key())


def decode_access_token(token: str) -> AccessClaims:
    """Verify an access token's signature, exp and jti.

    Args:
        token: Raw access JWT sent by the client.

    Returns:
        The validated claims; raises InvalidAccessToken for an invalid or expired token.
    """
    key = _get_jwt_key()
    try:
        claims = jwt.decode(token, key, algorithms=[settings.jwt.JWT_ALGORITHM]).claims
        _claims_registry.validate(claims)
    except JoseError as exc:
        raise InvalidAccessToken from exc
    return AccessClaims(user_id=int(claims["sub"]), jti=claims["jti"], exp=claims["exp"])


def hash_token(raw: str) -> str:
    """Hash a raw refresh token or verification code into the form persisted in the database.

    Args:
        raw: Raw refresh token or verification code.

    Returns:
        The SHA-256 hex digest.
    """
    return hashlib.sha256(raw.encode()).hexdigest()


def create_refresh_token() -> RefreshTokenPair:
    """Mint a new opaque refresh token together with its SHA-256 hash.

    Returns:
        The raw token and its hash.
    """
    raw = secrets.token_urlsafe(48)
    return RefreshTokenPair(raw=raw, token_hash=hash_token(raw))
