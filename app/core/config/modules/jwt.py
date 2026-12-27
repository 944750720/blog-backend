from pydantic import Field

from app.core.config.base import EnvSettings


class JWTSettings(EnvSettings):
    JWT_SECRET: str = Field(default=..., min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15

    @property
    def ACCESS_TOKEN_TTL_SECONDS(self) -> int:
        """Access-token lifetime shared by the JWT exp, cookie max-age and expires_in.

        Returns:
            The lifetime in whole seconds.
        """
        return self.ACCESS_TOKEN_EXPIRE_MINUTES * 60
