import uuid as uuid_pkg
from datetime import datetime

from sqlalchemy import Column, DateTime, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlmodel import Field, SQLModel


class Media(SQLModel, table=True):
    __tablename__: str = "media"

    media_id: int | None = Field(default=None, primary_key=True)
    media_uuid: uuid_pkg.UUID = Field(
        default_factory=uuid_pkg.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), unique=True, index=True, nullable=False),
    )
    media_type: str
    file_name: str
    original_filepath_url: str
    thumbnail_filepath_url: str | None = None
    file_size: int
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
