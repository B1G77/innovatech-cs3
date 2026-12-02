"""Settings from environment variables, read once at start-up.

The database connection uses the standard libpq variables (PGHOST, PGUSER, PGPASSWORD,
PGDATABASE, PGSSLMODE), so they are not repeated here.
"""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    public_url: str  # https://<cloudfront host>, no trailing slash
    base_path: str  # "" in production, "/test" in acceptance (Traefik strips it)
    keycloak_internal_url: str  # in-cluster Keycloak, for token, JWKS and logout calls
    realm: str
    client_id: str
    client_secret: str
    session_key: str  # Fernet key (urlsafe base64, 32 bytes)
    session_max_age: int = 8 * 3600
    # Accounts the HR page leaves out of its list and counters: the verify.sh test accounts.
    hidden_accounts: frozenset[str] = frozenset()

    @property
    def issuer(self) -> str:
        """Public issuer: Keycloak puts this in every token and the browser is sent here."""
        return f"{self.public_url}/auth/realms/{self.realm}"

    @property
    def internal_realm_url(self) -> str:
        return f"{self.keycloak_internal_url}/auth/realms/{self.realm}"

    @property
    def redirect_uri(self) -> str:
        return f"{self.public_url}{self.base_path}/callback"

    @property
    def cookie_path(self) -> str:
        return self.base_path or "/"

    @property
    def cookie_name(self) -> str:
        # hr-portal and hr-test share the host name, so their cookies need different names.
        return "portal_session" + self.base_path.replace("/", "_")

    @property
    def cookie_secure(self) -> bool:
        return self.public_url.startswith("https://")


def from_env() -> Settings:
    env = os.environ
    return Settings(
        public_url=env["PUBLIC_URL"].rstrip("/"),
        base_path=env.get("BASE_PATH", "").rstrip("/"),
        keycloak_internal_url=env.get(
            "KEYCLOAK_INTERNAL_URL", "http://keycloak.identity.svc.cluster.local:8080"
        ).rstrip("/"),
        realm=env.get("OIDC_REALM", "innovatech"),
        client_id=env.get("OIDC_CLIENT_ID", "hr-portal"),
        client_secret=env["OIDC_CLIENT_SECRET"],
        session_key=env["SESSION_KEY"],
        hidden_accounts=frozenset(a.strip().lower() for a in env.get("HIDDEN_ACCOUNTS", "").split(",") if a.strip()),
    )
