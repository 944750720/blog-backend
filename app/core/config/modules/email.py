from pydantic import Field

from app.core.config.base import EnvSettings


class EmailSettings(EnvSettings):
    """SMTP connection and sender settings for outgoing email."""

    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 465
    SMTP_USER: str = Field(default=...)
    SMTP_PASSWORD: str = Field(default=...)
    SMTP_FROM: str = Field(default=...)
    SMTP_USE_SSL: bool = True
