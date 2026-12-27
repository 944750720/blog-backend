import pytest
from pydantic import ValidationError
from pydantic_settings import BaseSettings

from app.core.config.modules.app import AppSettings
from app.core.config.modules.email import EmailSettings
from app.core.config.modules.jwt import JWTSettings
from app.core.config.modules.oauth import OAuthSettings
from app.core.config.settings import Settings


@pytest.mark.parametrize(
    "default_language, supported_languages, valid",
    [
        ("zh", ["zh", "en"], True),
        ("en", ["en"], True),
        ("ja", ["zh", "en"], False),
        ("zh", [], False),
    ],
)
def test_default_language_must_be_supported(
    default_language: str, supported_languages: list[str], valid: bool
) -> None:
    def build() -> AppSettings:
        return AppSettings(
            DEFAULT_LANGUAGE=default_language, SUPPORTED_LANGUAGES=supported_languages
        )

    if valid:
        assert default_language == build().DEFAULT_LANGUAGE
        return
    with pytest.raises(ValidationError, match="DEFAULT_LANGUAGE"):
        build()


@pytest.mark.parametrize(
    "settings_cls, missing_var",
    [
        (JWTSettings, "JWT_SECRET"),
        (EmailSettings, "SMTP_USER"),
        (OAuthSettings, "GITHUB_CLIENT_ID"),
    ],
)
def test_load_all_fails_on_missing_required_value(
    settings_cls: type[BaseSettings], missing_var: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(settings_cls.model_config, "env_file", None)
    monkeypatch.delenv(missing_var)
    with pytest.raises(ValidationError, match=missing_var):
        Settings().load_all()


@pytest.mark.parametrize(
    "settings_cls, field, env_value",
    [
        (JWTSettings, "JWT_SECRET", None),
        (AppSettings, "SESSION_SECRET", None),
        (EmailSettings, "SMTP_USER", None),
        (EmailSettings, "SMTP_PASSWORD", None),
        (EmailSettings, "SMTP_FROM", None),
        (OAuthSettings, "GITHUB_CLIENT_ID", None),
        (OAuthSettings, "GITHUB_CLIENT_SECRET", None),
        (OAuthSettings, "GOOGLE_CLIENT_ID", None),
        (OAuthSettings, "GOOGLE_CLIENT_SECRET", None),
        (JWTSettings, "JWT_SECRET", "too-short"),
        (AppSettings, "SESSION_SECRET", "too-short"),
    ],
)
def test_credentials_are_required_and_long_enough(
    monkeypatch: pytest.MonkeyPatch,
    settings_cls: type[BaseSettings],
    field: str,
    env_value: str | None,
) -> None:
    if env_value is None:
        monkeypatch.delenv(field)
    else:
        monkeypatch.setenv(field, env_value)
    with pytest.raises(ValidationError, match=field):
        settings_cls(_env_file=None)
