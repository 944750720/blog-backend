from datetime import datetime

from sqlmodel import Field

from app.models.mixins import TZ_DATETIME, CreatedAtMixin


class Subscriber(CreatedAtMixin, table=True):
    __tablename__: str = "subscribers"

    subscriber_id: int | None = Field(default=None, primary_key=True)
    email: str = Field(unique=True, index=True)
    confirmed_at: datetime | None = Field(default=None, sa_type=TZ_DATETIME)
    unsubscribed_at: datetime | None = Field(default=None, sa_type=TZ_DATETIME)
