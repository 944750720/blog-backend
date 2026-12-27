from sqlmodel import Field

from app.models.mixins import TimestampMixin


class Section(TimestampMixin, table=True):
    __tablename__: str = "sections"

    section_id: int | None = Field(default=None, primary_key=True)
    type: str
    title: str
    slug: str = Field(unique=True, index=True)
    description: str | None = None
    parent_id: int | None = Field(default=None, foreign_key="sections.section_id")
    is_active: bool = Field(default=True)
