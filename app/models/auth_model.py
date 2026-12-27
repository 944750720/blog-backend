from datetime import datetime
from typing import Literal

from sqlalchemy import String, UniqueConstraint
from sqlmodel import Field

from app.models.mixins import TZ_DATETIME, CreatedAtMixin

type CodePurpose = Literal["register", "reset_password"]
type OAuthProvider = Literal["github", "google"]


class VerificationCode(CreatedAtMixin, table=True):
    __tablename__: str = "verification_codes"

    code_id: int | None = Field(default=None, primary_key=True)
    email: str = Field(index=True)
    code_hash: str
    purpose: CodePurpose = Field(sa_type=String)
    expires_at: datetime = Field(sa_type=TZ_DATETIME)


class RefreshToken(CreatedAtMixin, table=True):
    __tablename__: str = "refresh_tokens"

    token_id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.user_id", index=True)
    token_hash: str = Field(unique=True, index=True)
    expires_at: datetime = Field(sa_type=TZ_DATETIME)


class SocialAccount(CreatedAtMixin, table=True):
    __tablename__: str = "social_accounts"
    __table_args__ = (UniqueConstraint("provider", "provider_user_id"),)

    social_account_id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.user_id", index=True)
    provider: OAuthProvider = Field(sa_type=String)
    provider_user_id: str
