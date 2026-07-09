from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, DateTime, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class Blog(SQLModel, table=True):
    __tablename__: str = "blogs"

    blog_id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.user_id", index=True)
    section_id: int | None = Field(default=None, foreign_key="sections.section_id", index=True)
    blog_slug: str = Field(unique=True, index=True)
    blog_title: str
    blog_description: str
    cover_url: str
    blog_content: dict = Field(default_factory=dict, sa_type=JSONB)
    is_published: bool = Field(default=False)
    is_archived: bool = Field(default=False)
    is_featured: bool = Field(default=False)
    views: int = Field(default=0)
    likes: int = Field(default=0)
    comments: int = Field(default=0)
    saves: int = Field(default=0)
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), onupdate=func.now()),
    )


class BlogComment(SQLModel, table=True):
    __tablename__: str = "blog_comments"

    comment_id: int | None = Field(default=None, primary_key=True)
    blog_id: int = Field(foreign_key="blogs.blog_id", index=True)
    user_id: int = Field(foreign_key="users.user_id", index=True)
    parent_id: int | None = Field(default=None, foreign_key="blog_comments.comment_id")
    comment: str
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), onupdate=func.now()),
    )


class BlogTag(SQLModel, table=True):
    __tablename__: str = "blog_tags"

    blog_id: int = Field(foreign_key="blogs.blog_id", primary_key=True)
    tag_id: int = Field(foreign_key="tags.tag_id", primary_key=True)


class BlogChunk(SQLModel, table=True):
    __tablename__: str = "blog_chunks"

    chunk_id: int | None = Field(default=None, primary_key=True)
    blog_id: int = Field(foreign_key="blogs.blog_id", index=True)
    chunk_index: int
    content: str
    embedding: list[float] | None = Field(
        default=None, sa_column=Column(Vector(1536), nullable=True)
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
