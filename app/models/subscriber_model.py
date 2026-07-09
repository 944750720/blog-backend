from datetime import datetime

from sqlalchemy import Column, DateTime, func
from sqlmodel import Field, SQLModel


class Subscriber(SQLModel, table=True):
    __tablename__: str = "subscribers"

    subscriber_id: int | None = Field(default=None, primary_key=True)
    email: str = Field(unique=True, index=True)
    is_confirmed: bool = Field(default=False)
    confirmed_at: datetime | None = None
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
    unsubscribed_at: datetime | None = None
