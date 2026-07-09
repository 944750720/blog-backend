from datetime import datetime
from typing import Literal

from sqlalchemy import Column, DateTime, String, func
from sqlmodel import Field, SQLModel

PaymentStatus = Literal["pending", "completed", "failed"]


class Coffee(SQLModel, table=True):
    __tablename__: str = "coffees"

    coffee_id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.user_id", index=True)
    stripe_session_id: str = Field(unique=True, index=True)
    payment_method: str
    amount: int
    currency: str = Field(default="usd")
    status: PaymentStatus = Field(sa_type=String)
    message: str | None = None
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
