import smtplib
from collections.abc import Iterable
from email.message import EmailMessage
from typing import Final, get_args

from celery.signals import worker_init
from jinja2 import Environment, FileSystemLoader, TemplateNotFound
from loguru import logger

from app.core.celery import celery_app
from app.core.config import settings
from app.core.config.base import PROJECT_ROOT
from app.models.auth_model import CodePurpose

_TEMPLATE_DIR: Final = PROJECT_ROOT / "static" / "template"
_jinja_env: Final = Environment(loader=FileSystemLoader(str(_TEMPLATE_DIR)), autoescape=True)

_TEMPLATE_NAME: Final = "verification.html"
_SMTP_TIMEOUT_SECONDS: Final = 30
_SUBJECTS: Final[dict[str, dict[CodePurpose, str]]] = {
    "zh": {"register": "注册验证码", "reset_password": "重置密码验证码"},
    "en": {
        "register": "Registration Code",
        "reset_password": "Password Reset Code",
    },
}


@celery_app.task(
    autoretry_for=(smtplib.SMTPException, OSError), max_retries=3, default_retry_delay=30
)
def send_verification_email(
    to_email: str, code: str, purpose: CodePurpose, language: str, expires_in_minutes: int
) -> None:
    """Render and send the verification email, retrying on SMTP failure.

    Args:
        to_email: Recipient address.
        code: Plaintext verification code.
        purpose: What the code is for; selects the subject.
        language: Template and subject language, "zh" or "en".
        expires_in_minutes: Code lifetime stated in the email.
    """
    template = _jinja_env.get_template(_template_name(language))
    html = template.render(code=code, expires_in_minutes=expires_in_minutes)

    subject = _SUBJECTS[language][purpose]

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.email.SMTP_FROM
    msg["To"] = to_email
    msg.set_content(html, subtype="html")

    smtp_cls = smtplib.SMTP_SSL if settings.email.SMTP_USE_SSL else smtplib.SMTP
    with smtp_cls(
        settings.email.SMTP_HOST, settings.email.SMTP_PORT, timeout=_SMTP_TIMEOUT_SECONDS
    ) as server:
        if not settings.email.SMTP_USE_SSL:
            server.starttls()
        server.login(settings.email.SMTP_USER, settings.email.SMTP_PASSWORD)
        server.send_message(msg)
    logger.info("Verification email sent to {}", to_email)


def check_email_language_coverage(languages: Iterable[str]) -> None:
    """Fail fast when a supported language lacks email subjects or a template.

    Args:
        languages: Languages the app is configured to serve.
    """
    purposes = set(get_args(CodePurpose.__value__))
    for language in languages:
        if _SUBJECTS.get(language, {}).keys() != purposes:
            raise RuntimeError(f"Email subjects for language {language!r} do not cover {purposes}")
        try:
            _jinja_env.get_template(_template_name(language))
        except TemplateNotFound as exc:
            raise RuntimeError(f"Missing email template {_template_name(language)}") from exc


@worker_init.connect
def _check_worker_config(**_: object) -> None:
    settings.load_all()
    check_email_language_coverage(settings.app.SUPPORTED_LANGUAGES)


def _template_name(language: str) -> str:
    return f"{language}/{_TEMPLATE_NAME}"
