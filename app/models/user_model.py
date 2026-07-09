import uuid as uuid_pkg
from datetime import datetime
from typing import Literal

from sqlalchemy import Column, DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlmodel import Field, SQLModel

UserRole = Literal["admin", "user"]


class User(SQLModel, table=True):
    __tablename__: str = "users"

    user_id: int | None = Field(default=None, primary_key=True)
    user_uuid: uuid_pkg.UUID = Field(
        default_factory=uuid_pkg.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), unique=True, index=True, nullable=False),
    )
    email: str = Field(unique=True, index=True)
    username: str = Field(unique=True, index=True)
    password_hash: str | None = None
    role: UserRole = Field(default="user", sa_type=String)
    avatar_url: str | None = None
    bio: str | None = None
    city: str | None = None
    ip_address: str | None = None
    longitude: float | None = None
    latitude: float | None = None
    is_active: bool = Field(default=True)
    is_verified: bool = Field(default=False)
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), onupdate=func.now()),
    )
