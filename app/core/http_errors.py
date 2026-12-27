"""HTTPException builders shared by the request-handling layers."""

from fastapi import HTTPException, status


def bad_request(detail: str) -> HTTPException:
    """Build the 400 raised for a request the client must correct.

    Args:
        detail: Message placed in the response body.

    Returns:
        An HTTPException with status 400.
    """
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def unauthorized(detail: str) -> HTTPException:
    """Build the 401 raised for any missing, invalid or rejected credential.

    Args:
        detail: Message placed in the response body.

    Returns:
        An HTTPException with status 401.
    """
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


def forbidden(detail: str) -> HTTPException:
    """Build the 403 raised when an authenticated caller may not proceed.

    Args:
        detail: Message placed in the response body.

    Returns:
        An HTTPException with status 403.
    """
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def conflict(detail: str) -> HTTPException:
    """Build the 409 raised when the request clashes with existing state.

    Args:
        detail: Message placed in the response body.

    Returns:
        An HTTPException with status 409.
    """
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def too_many_requests(detail: str) -> HTTPException:
    """Build the 429 raised when a rate limit is exceeded.

    Args:
        detail: Message placed in the response body.

    Returns:
        An HTTPException with status 429.
    """
    return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)
