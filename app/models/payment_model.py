from typing import Literal

from sqlalchemy import String
from sqlmodel import Field

from app.models.mixins import CreatedAtMixin

type PaymentStatus = Literal["pending", "completed", "failed"]


class Coffee(CreatedAtMixin, table=True):
    __tablename__: str = "coffees"

    coffee_id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.user_id", index=True)
    stripe_session_id: str = Field(unique=True, index=True)
    payment_method: str
    amount: int
    currency: str = Field(default="usd")
    status: PaymentStatus = Field(sa_type=String)
    message: str | None = None
