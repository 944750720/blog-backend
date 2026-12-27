from sqlmodel import Field

from app.models.mixins import TimestampMixin


class FriendLink(TimestampMixin, table=True):
    __tablename__: str = "friend_links"

    friend_link_id: int | None = Field(default=None, primary_key=True)
    logo_url: str
    site_url: str
    title: str
    description: str
