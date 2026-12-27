from datetime import timedelta

from app.core.config.base import EnvSettings


class AuthSettings(EnvSettings):
    """Refresh-token lifetime and auth cookie transport flags."""

    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    AUTH_COOKIE_SECURE: bool = True
    AUTH_COOKIE_DOMAIN: str | None = None

    @property
    def REFRESH_TOKEN_TTL(self) -> timedelta:
        """Refresh-token lifetime shared by the stored expires_at and the cookie max-age.

        Returns:
            The lifetime as a timedelta.
        """
        return timedelta(days=self.REFRESH_TOKEN_EXPIRE_DAYS)

    @property
    def REFRESH_TOKEN_TTL_SECONDS(self) -> int:
        """Refresh-token lifetime in seconds, for the cookie max-age.

        Returns:
            The lifetime in whole seconds.
        """
        return int(self.REFRESH_TOKEN_TTL.total_seconds())
