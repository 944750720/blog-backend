from datetime import datetime

from sqlalchemy import Column, DateTime, func
from sqlmodel import Field, SQLModel


class Section(SQLModel, table=True):
    __tablename__: str = "sections"

    section_id: int | None = Field(default=None, primary_key=True)
    type: str
    title: str
    slug: str = Field(unique=True, index=True)
    description: str | None = None
    parent_id: int | None = Field(default=None, foreign_key="sections.section_id")
    is_active: bool = Field(default=True)
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), onupdate=func.now()),
    )
