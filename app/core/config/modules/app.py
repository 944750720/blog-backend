from typing import Self

from pydantic import Field, model_validator

from app.core.config.base import EnvSettings


class AppSettings(EnvSettings):
    APP_NAME: str = "blog-backend"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]
    SESSION_SECRET: str = Field(default=..., min_length=32)
    DEFAULT_LANGUAGE: str = "zh"
    SUPPORTED_LANGUAGES: list[str] = ["zh", "en"]
    FORWARDED_ALLOW_IPS: str = "127.0.0.1"

    @model_validator(mode="after")
    def _default_language_is_supported(self) -> Self:
        if self.DEFAULT_LANGUAGE not in self.SUPPORTED_LANGUAGES:
            raise ValueError(
                f"DEFAULT_LANGUAGE {self.DEFAULT_LANGUAGE!r} is not in SUPPORTED_LANGUAGES"
            )
        return self
