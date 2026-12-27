from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

import uvicorn
from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import settings
from app.core.csrf import UNSAFE_METHODS, is_trusted_origin
from app.core.db import db_manager
from app.core.redis import close_redis, get_redis_client
from app.router.v1 import v1_router
from app.tasks.email_task import check_email_language_coverage


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings.load_all()
    check_email_language_coverage(settings.app.SUPPORTED_LANGUAGES)
    db_manager.init()
    await get_redis_client().ping()
    logger.info("Database + Redis initialized (ENV={})", settings.ENV)
    yield
    await close_redis()
    await db_manager.close()
    logger.info("Database + Redis disposed")


app: Final = FastAPI(
    title=settings.app.APP_NAME,
    debug=settings.app.DEBUG,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.app.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SessionMiddleware, secret_key=settings.app.SESSION_SECRET)


@app.middleware("http")
async def csrf_origin_middleware(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """Reject unsafe requests whose Origin is neither this API nor a configured frontend.

    Args:
        request: Incoming request.
        call_next: The next handler in the middleware chain.

    Returns:
        A 403 response for untrusted origins, else the downstream response.
    """
    if request.method not in UNSAFE_METHODS:
        return await call_next(request)
    origin = request.headers.get("Origin")
    own_origin = str(request.base_url).rstrip("/")
    if not is_trusted_origin(origin, own_origin, settings.app.CORS_ORIGINS):
        logger.warning("Blocked {} {} from origin {}", request.method, request.url.path, origin)
        return JSONResponse(
            {"detail": "Cross-origin request blocked"},
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return await call_next(request)


app.include_router(v1_router)


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    """Ping the database and report the running environment.
    \f
    Returns:
        Status and environment name.
    """
    await db_manager.ping()
    return {"status": "ok", "env": settings.ENV}


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.app.DEBUG,
        forwarded_allow_ips=settings.app.FORWARDED_ALLOW_IPS,
    )
