from typing import Final

import pytest
from pydantic import ValidationError

from app.schemas.auth_schema import LoginRequest, RegisterRequest, SendCodeRequest

_VALID: Final = {
    "email": "a@x.com",
    "username": "alice_01",
    "password": "12345678",
    "code": "123456",
}


@pytest.mark.parametrize(
    "field, value, accepted",
    [
        ("username", "ab", True),
        ("username", "a" * 30, True),
        ("username", "a", False),
        ("username", "a" * 31, False),
        ("username", "john doe", False),
        ("username", "李雷", False),
        ("username", "alice\n", False),
        ("password", "1234567", False),
        ("code", "12345", False),
        ("code", "1234567", False),
        ("code", "12345a", False),
        ("code", "１２３４５６", False),
    ],
)
def test_register_request_constraints(field: str, value: str, accepted: bool) -> None:
    payload = {**_VALID, field: value}
    if accepted:
        assert getattr(RegisterRequest(**payload), field) == value
        return
    with pytest.raises(ValidationError, match=field):
        RegisterRequest(**payload)


@pytest.mark.parametrize(
    "model, extra",
    [
        (SendCodeRequest, {"purpose": "register"}),
        (RegisterRequest, {k: v for k, v in _VALID.items() if k != "email"}),
        (LoginRequest, {"password": "12345678"}),
    ],
)
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("alice@example.com", "alice@example.com"),
        (" ＡＬＩＣＥ@Example.COM ", "alice@example.com"),
    ],
)
def test_request_email_is_normalized(
    model: type[SendCodeRequest | RegisterRequest | LoginRequest],
    extra: dict[str, str],
    raw: str,
    expected: str,
) -> None:
    assert model.model_validate({**extra, "email": raw}).email == expected
