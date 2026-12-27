import pytest

from app.core.i18n import negotiate_language


@pytest.mark.parametrize(
    "accept_language, expected",
    [
        ("", "zh"),
        ("en", "en"),
        ("en-US,en;q=0.9", "en"),
        ("fr-FR, en;q=0.8, zh;q=0.5", "en"),
        ("ZH-CN", "zh"),
        ("fr, de", "zh"),
        ("*", "zh"),
    ],
)
def test_negotiate_language(accept_language: str, expected: str) -> None:
    assert negotiate_language(accept_language, ["zh", "en"], "zh") == expected
