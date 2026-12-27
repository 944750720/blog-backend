"""Accept-Language negotiation."""

from collections.abc import Collection


def negotiate_language(accept_language: str, supported: Collection[str], default: str) -> str:
    """Pick the first supported language from an Accept-Language header, in header order.

    Args:
        accept_language: Raw Accept-Language header value; may be empty.
        supported: Two-letter language codes the app serves.
        default: Language used when the header names no supported one.

    Returns:
        A supported two-letter language code.
    """
    for part in accept_language.split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in supported:
            return code
    return default
