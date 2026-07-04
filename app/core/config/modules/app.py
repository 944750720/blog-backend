from app.core.config.base import EnvSettings


class AppSettings(EnvSettings):
    APP_NAME: str = "blog-backend"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]
    SESSION_SECRET: str = "change-me"
    DEFAULT_LANGUAGE: str = "zh"
    SUPPORTED_LANGUAGES: list[str] = ["zh", "en"]
