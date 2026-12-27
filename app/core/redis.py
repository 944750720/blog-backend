import functools

from redis.asyncio import Redis

from app.core.config import settings


@functools.cache
def get_redis_client() -> Redis:
    """Process-wide Redis client, created on first use.

    Returns:
        The cached client, decoding responses to str.
    """
    return Redis.from_url(settings.redis.REDIS_URL, decode_responses=True)


async def close_redis() -> None:
    """Close the process-wide Redis client and forget it; call once from the app lifespan."""
    await get_redis_client().aclose()
    get_redis_client.cache_clear()


async def get_redis() -> Redis:
    """Dependency: the process-wide Redis client.

    Returns:
        The client from get_redis_client.
    """
    return get_redis_client()
