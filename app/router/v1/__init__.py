from typing import Final

from fastapi import APIRouter

from app.core.config import settings
from app.router.v1 import auth_router

v1_router: Final = APIRouter(prefix=settings.app.API_V1_PREFIX)
v1_router.include_router(auth_router.router)
