import pytest

from app.core.patterns import normalize_email, to_username


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("octo", "octo"),
        ("John Doe", "John_Doe"),
        ("  a.b-c  ", "a_b_c"),
        ("ＡＢｃ１", "ABc1"),
        ("李雷", ""),
        ("x" * 40, "x" * 30),
    ],
)
def test_to_username(raw: str, expected: str) -> None:
    assert to_username(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("a@x.com", "a@x.com"),
        ("Main@X.COM", "main@x.com"),
        ("ＡＢ@ｘ.com", "ab@x.com"),
        (" a@x.com\t", "a@x.com"),
        ("a @x.com", "a@x.com"),
    ],
)
def test_normalize_email(raw: str, expected: str) -> None:
    assert normalize_email(raw) == expected
