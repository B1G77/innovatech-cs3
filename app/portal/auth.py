"""Keycloak integration: token verification (JWKS) and the confidential-client calls of the
backend-for-frontend login (authorisation code + PKCE).

The browser only ever talks to the public Keycloak URL. The portal itself calls Keycloak inside
the cluster, so token, JWKS and logout requests never leave the cluster.
"""
import base64
import hashlib
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
import jwt

from .config import Settings
from .rights import KNOWN_ROLES

# The portal's own client id must be in "aud": Keycloak adds it with an audience mapper on the
# hr-portal and verify clients, so a token issued to Grafana or Guacamole is refused here.
AUDIENCE = "hr-portal"


class InvalidToken(Exception):
    pass


@dataclass(frozen=True)
class Identity:
    """Who the token says the caller is. Rights still depend on the employee row (status)."""

    email: str
    name: str
    roles: frozenset


def identity_from_claims(claims: dict) -> Identity:
    email = (claims.get("email") or claims.get("preferred_username") or "").lower()
    if not email:
        raise InvalidToken("token has no e-mail claim")
    roles = frozenset(claims.get("realm_access", {}).get("roles", [])) & KNOWN_ROLES
    return Identity(email=email, name=claims.get("name") or email, roles=roles)


class TokenVerifier:
    def __init__(self, settings: Settings):
        self._issuer = settings.issuer
        self._jwks = jwt.PyJWKClient(
            f"{settings.internal_realm_url}/protocol/openid-connect/certs", cache_keys=True, lifespan=300
        )

    def verify(self, token: str, audience: str = AUDIENCE) -> dict:
        try:
            key = self._jwks.get_signing_key_from_jwt(token).key
            return jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                issuer=self._issuer,
                audience=audience,
                options={"require": ["exp", "iat", "iss", "aud"]},
                leeway=30,  # small clock skew between the nodes and Keycloak
            )
        except jwt.PyJWTError as exc:
            raise InvalidToken(str(exc)) from exc


def new_login_state() -> dict:
    """state (CSRF on the callback), nonce (binds the ID token) and the PKCE verifier."""
    return {
        "state": secrets.token_urlsafe(24),
        "nonce": secrets.token_urlsafe(24),
        "verifier": secrets.token_urlsafe(48),
    }


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


class OIDCClient:
    def __init__(self, settings: Settings):
        self._s = settings
        self._http = httpx.Client(timeout=10)

    def authorize_url(self, login: dict) -> str:
        query = urlencode(
            {
                "client_id": self._s.client_id,
                "response_type": "code",
                "scope": "openid email profile",
                "redirect_uri": self._s.redirect_uri,
                "state": login["state"],
                "nonce": login["nonce"],
                "code_challenge": pkce_challenge(login["verifier"]),
                "code_challenge_method": "S256",
            }
        )
        return f"{self._s.issuer}/protocol/openid-connect/auth?{query}"

    def _post(self, endpoint: str, data: dict) -> httpx.Response:
        return self._http.post(
            f"{self._s.internal_realm_url}/protocol/openid-connect/{endpoint}",
            data=data,
            auth=(self._s.client_id, self._s.client_secret),
        )

    def exchange_code(self, code: str, verifier: str) -> dict:
        resp = self._post(
            "token",
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self._s.redirect_uri,
                "code_verifier": verifier,
            },
        )
        if resp.status_code != 200:
            raise InvalidToken(f"code exchange failed: HTTP {resp.status_code}")
        return resp.json()

    def refresh(self, refresh_token: str) -> dict:
        """Fails once the user is disabled or the session has ended in Keycloak."""
        resp = self._post("token", {"grant_type": "refresh_token", "refresh_token": refresh_token})
        if resp.status_code != 200:
            raise InvalidToken(f"refresh failed: HTTP {resp.status_code}")
        return resp.json()

    def logout(self, refresh_token: str) -> None:
        """Ends the Keycloak session too, not only the portal cookie."""
        try:
            self._post("logout", {"refresh_token": refresh_token})
        except httpx.HTTPError:
            pass  # the cookie is removed anyway; Keycloak ends the session at its idle timeout
