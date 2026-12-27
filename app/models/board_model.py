from sqlmodel import Field, SQLModel

from app.models.mixins import TimestampMixin


class Board(SQLModel, table=True):
    __tablename__: str = "boards"

    board_id: int | None = Field(default=None, primary_key=True)
    title: str
    description: str


class BoardComment(TimestampMixin, table=True):
    __tablename__: str = "board_comments"

    comment_id: int | None = Field(default=None, primary_key=True)
    board_id: int = Field(foreign_key="boards.board_id", index=True)
    user_id: int = Field(foreign_key="users.user_id", index=True)
    parent_id: int | None = Field(default=None, foreign_key="board_comments.comment_id")
    comment: str
