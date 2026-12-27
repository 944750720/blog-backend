from pydantic import Field

from app.core.config.base import EnvSettings


class OAuthSettings(EnvSettings):
    """OAuth client credentials and the frontend callback URL."""

    GITHUB_CLIENT_ID: str = Field(default=...)
    GITHUB_CLIENT_SECRET: str = Field(default=...)
    GOOGLE_CLIENT_ID: str = Field(default=...)
    GOOGLE_CLIENT_SECRET: str = Field(default=...)
    FRONTEND_OAUTH_CALLBACK_URL: str = "http://localhost:3000/oauth/callback"
