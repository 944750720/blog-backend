from sqlmodel import Field

from app.models.mixins import TimestampMixin


class Seo(TimestampMixin, table=True):
    __tablename__: str = "seo"

    seo_id: int | None = Field(default=None, primary_key=True)
    page_path: str = Field(unique=True, index=True)
    title: str
    description: str
    keywords: str
