from sqlmodel import Field

from app.models.mixins import TimestampMixin


class Tag(TimestampMixin, table=True):
    __tablename__: str = "tags"

    tag_id: int | None = Field(default=None, primary_key=True)
    title: str
    slug: str = Field(unique=True, index=True)
