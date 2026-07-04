import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]

ENV = os.getenv("ENV", "development")
ENV_FILE = PROJECT_ROOT / "secret" / f".env.{ENV}"


class EnvSettings(BaseSettings):
    """Base class for all settings modules: loads secret/.env.{ENV} per ENV.

    Environment variables take precedence over the file.
    """

    model_config = SettingsConfigDict(
        env_file=ENV_FILE if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )
