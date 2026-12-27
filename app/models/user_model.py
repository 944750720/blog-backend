import uuid as uuid_pkg
from typing import Final, Literal

from sqlalchemy import Index, String
from sqlmodel import Field

from app.models.mixins import TimestampMixin

type UserRole = Literal["admin", "user"]

USERNAME_UNIQUE_INDEX: Final = "ix_users_username"


class User(TimestampMixin, table=True):
    __tablename__: str = "users"
    __table_args__ = (Index(USERNAME_UNIQUE_INDEX, "username", unique=True),)

    user_id: int | None = Field(default=None, primary_key=True)
    user_uuid: uuid_pkg.UUID = Field(default_factory=uuid_pkg.uuid4, unique=True, index=True)
    email: str = Field(unique=True, index=True)
    username: str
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
