from app.core.config.base import EnvSettings


class DatabaseSettings(EnvSettings):
    DB_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/blog"
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10

    @property
    def sync_url(self) -> str:
        """Sync-driver URL used by Alembic migrations."""
        return self.DB_URL.replace("+asyncpg", "+psycopg2")
