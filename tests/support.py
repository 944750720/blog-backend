from unittest.mock import AsyncMock, MagicMock

from sqlalchemy.exc import IntegrityError

from app.core.oauth import OAuthProfile
from app.models.user_model import User


def first_row(row: object) -> MagicMock:
    """Build an `exec()` result whose `.first()` yields `row`.

    Args:
        row: Value `.first()` returns.

    Returns:
        A mock usable as the awaited result of `session.exec`.
    """
    return MagicMock(first=MagicMock(return_value=row))


def savepoint(error: Exception | None = None) -> AsyncMock:
    """Build a `begin_nested()` context whose exit raises `error`, as a failed flush would.

    Args:
        error: Exception raised on exit; None for a clean exit.

    Returns:
        An async context-manager mock.
    """
    nested = AsyncMock()
    nested.__aexit__.side_effect = error
    return nested


def integrity_error(constraint: str) -> IntegrityError:
    """Build the IntegrityError Postgres raises when `constraint` is violated.

    Args:
        constraint: Name of the violated unique constraint or index.

    Returns:
        The IntegrityError naming `constraint`.
    """
    return IntegrityError(
        "INSERT", {}, Exception(f'duplicate key value violates unique constraint "{constraint}"')
    )


def persist_on_add(session: AsyncMock) -> None:
    """Give every `User` passed to `session.add` a primary key, as a flush would.

    Args:
        session: Mock session whose `add` gets the side effect.
    """

    def assign_id(obj: object) -> None:
        if isinstance(obj, User):
            obj.user_id = 1

    session.add.side_effect = assign_id


def make_user(
    *,
    is_active: bool = True,
    password_hash: str | None = None,
) -> User:
    """Build a persisted-looking user for service tests.

    Args:
        is_active: Whether the account is active.
        password_hash: Stored hash; None for an OAuth-only account.

    Returns:
        A User with `user_id` 1.
    """
    return User(
        user_id=1,
        email="a@x.com",
        username="alice",
        is_active=is_active,
        password_hash=password_hash,
    )


def make_profile(*, verified_email: str | None = "a@x.com", username: str = "octo") -> OAuthProfile:
    """Build a provider identity for OAuth service tests.

    Args:
        verified_email: Provider-verified email; None when the provider vouches for none.
        username: Provider username.

    Returns:
        An OAuthProfile with provider user id "1".
    """
    return OAuthProfile(
        provider_user_id="1",
        verified_email=verified_email,
        username=username,
        avatar_url=None,
    )
