import asyncio
import functools
from dataclasses import dataclass
from typing import Any

import httpx
from authlib.integrations.starlette_client import OAuth, OAuthError, StarletteOAuth2App
from starlette.requests import Request
from starlette.responses import RedirectResponse

from app.core.config import settings
from app.core.patterns import normalize_email
from app.models.auth_model import OAuthProvider


@dataclass(frozen=True, slots=True)
class OAuthProfile:
    """Provider-agnostic identity extracted from an OAuth sign-in.

    `verified_email` is None when the provider vouches for no address; unverified
    addresses are dropped at extraction so they can never reach account linking.
    """

    provider_user_id: str
    verified_email: str | None
    username: str
    avatar_url: str | None


class OAuthProviderError(Exception):
    """Raised when the provider rejects the authorization or its API call fails."""


async def start_oauth_redirect(
    provider: OAuthProvider, request: Request, redirect_uri: str
) -> RedirectResponse:
    """Build the redirect to the provider's consent page and store the OAuth state.

    Args:
        provider: Registered provider name.
        request: Incoming request; its session stores the OAuth state.
        redirect_uri: Callback URL the provider sends the browser back to.

    Returns:
        The redirect; raises OAuthProviderError when the provider cannot be reached.
    """
    client = _get_oauth_client(provider)
    try:
        return await client.authorize_redirect(request, redirect_uri)
    except (OAuthError, httpx.HTTPError) as exc:
        raise OAuthProviderError(str(exc)) from exc


async def fetch_oauth_profile(provider: OAuthProvider, request: Request) -> OAuthProfile:
    """Exchange the callback's authorization code and resolve the signed-in identity.

    Args:
        provider: Registered provider name.
        request: Callback request carrying the provider's authorization response.

    Returns:
        The provider-agnostic profile; raises OAuthProviderError when the provider fails.
    """
    client = _get_oauth_client(provider)
    try:
        token_data = await client.authorize_access_token(request)
        return await _profile_from_token(provider, client, token_data)
    except (OAuthError, httpx.HTTPError) as exc:
        raise OAuthProviderError(str(exc)) from exc


@functools.cache
def _get_oauth() -> OAuth:
    """Build the OAuth registry with the GitHub and Google providers configured.

    Returns:
        The cached registry with "github" and "google" registered.
    """
    oauth = OAuth()
    oauth.register(
        name="github",
        client_id=settings.oauth.GITHUB_CLIENT_ID,
        client_secret=settings.oauth.GITHUB_CLIENT_SECRET,
        access_token_url="https://github.com/login/oauth/access_token",
        authorize_url="https://github.com/login/oauth/authorize",
        api_base_url="https://api.github.com/",
        client_kwargs={"scope": "user:email", "code_challenge_method": "S256"},
    )
    oauth.register(
        name="google",
        client_id=settings.oauth.GOOGLE_CLIENT_ID,
        client_secret=settings.oauth.GOOGLE_CLIENT_SECRET,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
    )
    return oauth


def _get_oauth_client(provider: OAuthProvider) -> StarletteOAuth2App:
    """Look up the registered authlib client for a provider.

    Args:
        provider: Registered provider name.

    Returns:
        The client; raises RuntimeError when the registry lacks the provider.
    """
    client: StarletteOAuth2App | None = _get_oauth().create_client(provider)
    if client is None:
        raise RuntimeError(f"OAuth provider {provider!r} is not registered")
    return client


async def _profile_from_token(
    provider: OAuthProvider, client: StarletteOAuth2App, token_data: dict[str, Any]
) -> OAuthProfile:
    match provider:
        case "github":
            return await _fetch_github_profile(client, token_data)
        case "google":
            return _google_profile(token_data["userinfo"])


async def _fetch_github_profile(
    client: StarletteOAuth2App, token_data: dict[str, Any]
) -> OAuthProfile:
    profile_resp, emails_resp = await asyncio.gather(
        client.get("user", token=token_data),
        client.get("user/emails", token=token_data),
    )
    return _github_profile(_success_json(profile_resp), _success_json(emails_resp))


def _github_profile(profile: dict[str, Any], emails: list[dict[str, Any]]) -> OAuthProfile:
    """Build a profile from GitHub `/user` and `/user/emails`, preferring the primary address.

    Args:
        profile: The `/user` response body.
        emails: The `/user/emails` response body.

    Returns:
        The profile, with `verified_email` set only when GitHub verified the address.
    """
    verified = [e for e in emails if e["verified"]]
    chosen = min(verified, key=lambda e: not e["primary"], default=None)
    return OAuthProfile(
        provider_user_id=str(profile["id"]),
        verified_email=normalize_email(chosen["email"]) if chosen else None,
        username=profile["login"],
        avatar_url=profile.get("avatar_url"),
    )


def _google_profile(userinfo: dict[str, Any]) -> OAuthProfile:
    """Build a profile from the validated OIDC id_token claims.

    Args:
        userinfo: The id_token claims authlib parsed from the token response.

    Returns:
        The profile, with `verified_email` set only when `email_verified` is literally true.
    """
    verified = userinfo.get("email_verified") is True
    return OAuthProfile(
        provider_user_id=userinfo["sub"],
        verified_email=normalize_email(userinfo["email"]) if verified else None,
        username=userinfo.get("name", ""),
        avatar_url=userinfo.get("picture"),
    )


def _success_json(response: httpx.Response) -> Any:
    return response.raise_for_status().json()
