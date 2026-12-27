import smtplib
from typing import Final
from unittest.mock import MagicMock

import pytest

from app.models.auth_model import CodePurpose
from app.tasks import email_task

_FR_SUBJECTS: Final[dict[CodePurpose, str]] = {
    "register": "Code d'inscription",
    "reset_password": "Code de réinitialisation",
}


@pytest.mark.parametrize(
    "languages, extra_subjects, error",
    [
        (["zh", "en"], {}, None),
        ([], {}, None),
        (["zh", "fr"], {}, "Email subjects for language 'fr'"),
        (["en"], {"en": {"register": "Registration Code"}}, "Email subjects for language 'en'"),
        (["fr"], {"fr": _FR_SUBJECTS}, "Missing email template fr/verification.html"),
    ],
)
def test_check_language_coverage(
    monkeypatch: pytest.MonkeyPatch,
    languages: list[str],
    extra_subjects: dict[str, dict[CodePurpose, str]],
    error: str | None,
) -> None:
    for language, subjects in extra_subjects.items():
        monkeypatch.setitem(email_task._SUBJECTS, language, subjects)

    if error is None:
        email_task.check_email_language_coverage(languages)
        return
    with pytest.raises(RuntimeError, match=error):
        email_task.check_email_language_coverage(languages)


@pytest.mark.parametrize(
    "language, subject, expiry",
    [
        ("zh", "注册验证码", "验证码 7 分钟内有效"),
        ("en", "Registration Code", "This code expires in 7 minutes."),
    ],
)
def test_send_verification_email_states_code_and_expiry(
    monkeypatch: pytest.MonkeyPatch, language: str, subject: str, expiry: str
) -> None:
    smtp = MagicMock()
    monkeypatch.setattr(smtplib, "SMTP", smtp)
    monkeypatch.setattr(smtplib, "SMTP_SSL", smtp)

    email_task.send_verification_email("a@x.com", "123456", "register", language, 7)

    message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
    assert message["Subject"] == subject
    assert "123456" in message.get_content()
    assert expiry in message.get_content()
    assert smtp.call_args.kwargs["timeout"] > 0
