from typing import Final

from celery import Celery

from app.core.config import settings

celery_app: Final = Celery("blog_worker", broker=settings.redis.CELERY_BROKER_URL)

celery_app.conf.update(
    task_ignore_result=True,
    task_default_queue="default",
)

celery_app.autodiscover_tasks(["app"])
