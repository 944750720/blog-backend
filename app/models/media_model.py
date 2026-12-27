import uuid as uuid_pkg

from sqlmodel import Field

from app.models.mixins import CreatedAtMixin


class Media(CreatedAtMixin, table=True):
    __tablename__: str = "media"

    media_id: int | None = Field(default=None, primary_key=True)
    media_uuid: uuid_pkg.UUID = Field(default_factory=uuid_pkg.uuid4, unique=True, index=True)
    media_type: str
    file_name: str
    original_filepath_url: str
    thumbnail_filepath_url: str | None = None
    file_size: int
