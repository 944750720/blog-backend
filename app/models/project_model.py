from datetime import datetime

from sqlalchemy import Column, DateTime, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class Project(SQLModel, table=True):
    __tablename__: str = "projects"

    project_id: int | None = Field(default=None, primary_key=True)
    title: str
    slug: str = Field(unique=True, index=True)
    description: str
    cover_url: str | None = None
    demo_url: str | None = None
    repo_url: str | None = None
    tech_stack: list[str] = Field(default_factory=list, sa_type=JSONB)
    is_featured: bool = Field(default=False)
    sort_order: int = Field(default=0)
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), onupdate=func.now()),
    )
