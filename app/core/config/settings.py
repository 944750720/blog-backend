from functools import cached_property
from typing import Final

from app.core.config.base import ENV
from app.core.config.modules.ai import AISettings
from app.core.config.modules.app import AppSettings
from app.core.config.modules.auth import AuthSettings
from app.core.config.modules.aws import AWSSettings
from app.core.config.modules.database import DatabaseSettings
from app.core.config.modules.email import EmailSettings
from app.core.config.modules.jwt import JWTSettings
from app.core.config.modules.oauth import OAuthSettings
from app.core.config.modules.redis import RedisSettings
from app.core.config.modules.stripe import StripeSettings


class Settings:
    """Aggregates per-module settings with lazy initialization."""

    ENV: str = ENV

    @cached_property
    def app(self) -> AppSettings:
        return AppSettings()

    @cached_property
    def database(self) -> DatabaseSettings:
        return DatabaseSettings()

    @cached_property
    def email(self) -> EmailSettings:
        """SMTP settings, built on first access.

        Returns:
            The cached EmailSettings instance.
        """
        return EmailSettings()

    @cached_property
    def jwt(self) -> JWTSettings:
        return JWTSettings()

    @cached_property
    def auth(self) -> AuthSettings:
        """Refresh-token and auth cookie settings, built on first access.

        Returns:
            The cached AuthSettings instance.
        """
        return AuthSettings()

    @cached_property
    def oauth(self) -> OAuthSettings:
        """OAuth provider credentials, built on first access.

        Returns:
            The cached OAuthSettings instance.
        """
        return OAuthSettings()

    @cached_property
    def redis(self) -> RedisSettings:
        return RedisSettings()

    @cached_property
    def aws(self) -> AWSSettings:
        return AWSSettings()

    @cached_property
    def stripe(self) -> StripeSettings:
        return StripeSettings()

    @cached_property
    def ai(self) -> AISettings:
        return AISettings()

    def load_all(self) -> None:
        """Instantiate every settings module so a missing required value fails at startup."""
        for name, attr in vars(type(self)).items():
            if isinstance(attr, cached_property):
                getattr(self, name)


settings: Final = Settings()
