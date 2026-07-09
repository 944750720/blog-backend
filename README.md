# Blog Backend

FastAPI + SQLModel + PostgreSQL (pgvector) + Redis + Celery

## Prerequisites

- Python >= 3.13, [uv](https://docs.astral.sh/uv/)
- Docker & Docker Compose

## Quick Start

```bash
# Start PostgreSQL + Redis
docker compose up -d

# Install dependencies
uv sync

# Run database migrations
uv run alembic upgrade head

# Start dev server
uv run python -m app.main
```

## Database Migrations

```bash
# Apply all pending migrations
uv run alembic upgrade head

# Generate a new migration after modifying models
uv run alembic revision --autogenerate -m "describe your change"

# View current migration version
uv run alembic current

# View migration history
uv run alembic history

# Rollback one migration
uv run alembic downgrade -1

# Rollback to clean slate
uv run alembic downgrade base
```
