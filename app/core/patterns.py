"""Email, username and verification-code rules shared by request schemas and services."""

import re
import unicodedata
from typing import Final

USERNAME_MIN_LENGTH: Final = 2
USERNAME_MAX_LENGTH: Final = 30
_USERNAME_CHARS: Final = "a-zA-Z0-9_"
PATTERN_USERNAME: Final = f"^[{_USERNAME_CHARS}]+$"
VERIFICATION_CODE_DIGITS: Final = 6
PATTERN_VERIFICATION_CODE: Final = rf"^[0-9]{{{VERIFICATION_CODE_DIGITS}}}$"

_PATTERN_USERNAME_DISALLOWED: Final = re.compile(f"[^{_USERNAME_CHARS}]+")


def to_username(raw: str) -> str:
    """Fold free text into the username charset and maximum length.

    The result may be shorter than USERNAME_MIN_LENGTH, even empty.

    Args:
        raw: Free text such as a provider login or an email local part.

    Returns:
        The folded text, at most USERNAME_MAX_LENGTH characters.
    """
    folded = _PATTERN_USERNAME_DISALLOWED.sub("_", unicodedata.normalize("NFKC", raw)).strip("_")
    return folded[:USERNAME_MAX_LENGTH]


def normalize_email(email: str) -> str:
    """Fold an email address to the single form it is stored, looked up and rate-limited by.

    Args:
        email: Address as entered by the user or reported by an OAuth provider.

    Returns:
        The NFKC-folded address with all whitespace removed, lowercased.
    """
    return "".join(unicodedata.normalize("NFKC", email).split()).lower()
