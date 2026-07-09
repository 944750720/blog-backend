from datetime import datetime

from sqlalchemy import Column, DateTime, func
from sqlmodel import Field, SQLModel


class Seo(SQLModel, table=True):
    __tablename__: str = "seo"

    seo_id: int | None = Field(default=None, primary_key=True)
    page_path: str = Field(unique=True, index=True)
    title: str
    description: str
    keywords: str
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), onupdate=func.now()),
    )
