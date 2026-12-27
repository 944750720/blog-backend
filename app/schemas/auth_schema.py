import uuid as uuid_pkg
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.core.patterns import (
    PATTERN_USERNAME,
    PATTERN_VERIFICATION_CODE,
    USERNAME_MAX_LENGTH,
    USERNAME_MIN_LENGTH,
    normalize_email,
)
from app.models.auth_model import CodePurpose
from app.models.user_model import UserRole

type NormalizedEmail = Annotated[EmailStr, AfterValidator(normalize_email)]


class OAuthCallbackError(StrEnum):
    """Error code sent to the frontend in the OAuth callback URL fragment."""

    EMAIL_UNVERIFIED = "email_unverified"
    ACCOUNT_DISABLED = "account_disabled"
    PROVIDER_ERROR = "provider_error"


class SendCodeRequest(BaseModel):
    """Request a verification code for an email and purpose."""

    model_config = ConfigDict(frozen=True)

    email: NormalizedEmail
    purpose: CodePurpose


class RegisterRequest(BaseModel):
    """Create a password account using a register verification code."""

    model_config = ConfigDict(frozen=True)

    email: NormalizedEmail
    username: str = Field(
        min_length=USERNAME_MIN_LENGTH,
        max_length=USERNAME_MAX_LENGTH,
        pattern=PATTERN_USERNAME,
    )
    password: str = Field(min_length=8)
    code: str = Field(pattern=PATTERN_VERIFICATION_CODE)


class LoginRequest(BaseModel):
    """Email and password sign-in."""

    model_config = ConfigDict(frozen=True)

    email: NormalizedEmail
    password: str


class UserResponse(BaseModel):
    """Public-safe user representation, built from a User ORM instance."""

    model_config = ConfigDict(frozen=True, from_attributes=True)

    user_uuid: uuid_pkg.UUID
    email: str
    username: str
    role: UserRole
    avatar_url: str | None = None
    is_verified: bool
    created_at: datetime


class AuthResponse(BaseModel):
    """Returned alongside the auth cookies; the tokens themselves never appear in a body."""

    model_config = ConfigDict(frozen=True)

    user: UserResponse
    expires_in: int


class MessageResponse(BaseModel):
    """Plain acknowledgement message."""

    model_config = ConfigDict(frozen=True)

    message: str
