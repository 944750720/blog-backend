from datetime import datetime
from typing import Literal

from sqlalchemy import Column, DateTime, String, UniqueConstraint, func
from sqlmodel import Field, SQLModel

CodePurpose = Literal["register", "reset_password", "login"]


class VerificationCode(SQLModel, table=True):
    __tablename__: str = "verification_codes"

    code_id: int | None = Field(default=None, primary_key=True)
    email: str = Field(index=True)
    code: str
    purpose: CodePurpose = Field(sa_type=String)
    expires_at: datetime
    is_used: bool = Field(default=False)
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )


class RefreshToken(SQLModel, table=True):
    __tablename__: str = "refresh_tokens"

    token_id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.user_id", index=True)
    token_hash: str = Field(unique=True, index=True)
    expires_at: datetime
    is_revoked: bool = Field(default=False)
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )


class SocialAccount(SQLModel, table=True):
    __tablename__: str = "social_accounts"
    __table_args__ = (UniqueConstraint("provider", "provider_user_id"),)

    social_account_id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.user_id", index=True)
    provider: str
    provider_user_id: str
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
