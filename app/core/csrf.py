"""Origin check for state-changing requests authenticated by ambient cookies.

SameSite already stops cross-site requests; this also stops same-site, cross-origin
ones (a sibling subdomain), which SameSite treats as trusted.
"""

from collections.abc import Collection
from typing import Final

UNSAFE_METHODS: Final = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def is_trusted_origin(origin: str | None, own_origin: str, allowed: Collection[str]) -> bool:
    """Return whether an unsafe request's Origin may proceed.

    Args:
        origin: The request's Origin header; None when absent, which is trusted.
        own_origin: This app's own origin.
        allowed: Additional trusted origins.

    Returns:
        True when the origin is missing, equals `own_origin`, or is in `allowed`.
    """
    if origin is None:
        return True
    return origin == own_origin or origin in allowed
