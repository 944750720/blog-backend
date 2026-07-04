from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import settings
from app.core.db import db_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_manager.init()
    logger.info("Database engine initialized (ENV={})", settings.ENV)
    yield
    await db_manager.close()
    logger.info("Database engine disposed")


app = FastAPI(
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
async def language_middleware(request: Request, call_next):
    """Parse Accept-Language and inject the language into request.state.language."""
    accept = request.headers.get("Accept-Language", "")
    language = settings.app.DEFAULT_LANGUAGE
    for part in accept.split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in settings.app.SUPPORTED_LANGUAGES:
            language = code
            break
    request.state.language = language
    return await call_next(request)


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    await db_manager.ping()
    return {"status": "ok", "env": settings.ENV}


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=settings.app.DEBUG)
