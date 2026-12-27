"""Column mixins shared by table models."""

from datetime import UTC, datetime
from functools import partial
from typing import Any, Final

from sqlalchemy import DateTime, func
from sqlmodel import Field, SQLModel

TZ_DATETIME: Final[Any] = DateTime(timezone=True)


class CreatedAtMixin(SQLModel):
    """Adds a `created_at` column stamped at construction, with a database default for raw SQL."""

    created_at: datetime = Field(
        default_factory=partial(datetime.now, UTC),
        sa_type=TZ_DATETIME,
        sa_column_kwargs={"server_default": func.now()},
        nullable=False,
    )


class TimestampMixin(CreatedAtMixin):
    """Adds `created_at` plus an `updated_at` column refreshed on every ORM update."""

    updated_at: datetime | None = Field(
        default=None,
        sa_type=TZ_DATETIME,
        sa_column_kwargs={"onupdate": func.now()},
    )
