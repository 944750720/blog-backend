from datetime import datetime

from sqlalchemy import Column, DateTime, func
from sqlmodel import Field, SQLModel


class Board(SQLModel, table=True):
    __tablename__: str = "boards"

    board_id: int | None = Field(default=None, primary_key=True)
    title: str
    description: str


class BoardComment(SQLModel, table=True):
    __tablename__: str = "board_comments"

    comment_id: int | None = Field(default=None, primary_key=True)
    board_id: int = Field(foreign_key="boards.board_id", index=True)
    user_id: int = Field(foreign_key="users.user_id", index=True)
    parent_id: int | None = Field(default=None, foreign_key="board_comments.comment_id")
    comment: str
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), onupdate=func.now()),
    )
