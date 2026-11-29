"""Fakes for the three outside dependencies (database, JWKS verification, Keycloak calls), so the
tests exercise the real routes, rights and session handling without a network."""
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from portal.auth import InvalidToken
from portal.config import Settings
from portal.db import OFFBOARDABLE, Conflict, DatabaseUnavailable, NotFound
from portal.main import create_app

DOMAIN = "innovatech.test"
# token -> (e-mail, realm roles); employee rows are created by FakeRepo below.
ACCOUNTS = {
    "hr": ("test-hr", ["hr-admin", "employee"]),
    "developer": ("test-developer", ["employee"]),
    "finance": ("test-finance", ["employee"]),
    "it": ("test-it", ["it-admin", "employee"]),
    "norole": ("test-norole", ["offline_access"]),
    "inactive": ("test-inactive", ["hr-admin", "employee"]),
}


def email(account: str) -> str:
    return f"{ACCOUNTS[account][0]}@{DOMAIN}"


class FakeRepo:
    def __init__(self):
        self.down = False
        self.employees: dict[int, dict] = {}
        self.audit: list[dict] = []
        roles = {"hr": "hr", "developer": "developer", "finance": "finance", "it": "it-admin",
                 "norole": "developer", "inactive": "hr"}
        for account, role in roles.items():
            status = "offboarding" if account == "inactive" else "active"
            self._insert(account.title(), email(account), "Test", role, status)

    def _insert(self, name, mail, department, role, status):
        now = datetime.now(timezone.utc)
        row = {"id": len(self.employees) + 1, "name": name, "email": mail, "department": department,
               "status": status, "role": role, "created_at": now, "updated_at": now}
        self.employees[row["id"]] = row
        return row

    def _check(self):
        if self.down:
            raise DatabaseUnavailable("down")

    def id_of(self, account: str) -> int:
        return next(e["id"] for e in self.employees.values() if e["email"] == email(account))

    def get_employee_by_email(self, mail):
        self._check()
        return next((e for e in self.employees.values() if e["email"].lower() == mail.lower()), None)

    def get_employee(self, employee_id):
        self._check()
        return self.employees.get(employee_id)

    def list_employees(self):
        self._check()
        return list(self.employees.values())

    def create_employee(self, name, mail, department, role, actor):
        self._check()
        if self.get_employee_by_email(mail):
            raise Conflict("an employee with this e-mail address exists")
        row = self._insert(name, mail, department, role, "onboarding")
        self.audit.append({"id": len(self.audit) + 1, "at": datetime.now(timezone.utc), "actor": actor,
                           "action": "onboard.requested", "employee_id": row["id"], "detail": {"role": role}})
        return row

    def request_offboard(self, employee_id, actor):
        return self._change_status(employee_id, OFFBOARDABLE, "offboarding", "offboard.requested", actor)

    def request_retry(self, employee_id, actor):
        self._check()
        failures =[a["action"] for a in self.audit
                    if a["employee_id"] == employee_id and a["action"] in ("onboard.failed", "offboard.failed")]
        row = self.employees.get(employee_id)
        if row is not None and row["status"] == "failed" and not failures:
            raise Conflict("no failed workflow on record to retry")
        if failures and failures[-1] == "offboard.failed":
            return self._change_status(employee_id, ("failed",), "offboarding", "offboard.requested", actor)
        return self._change_status(employee_id, ("failed",), "onboarding", "onboard.requested", actor)

    def _change_status(self, employee_id, allowed_from, new_status, action, actor):
        self._check()
        row = self.employees.get(employee_id)
        if row is None:
            raise NotFound("no such employee")
        if row["status"] not in allowed_from:
            raise Conflict(f"status is {row['status']}")
        previous = row["status"]
        row["status"], row["updated_at"] = new_status, datetime.now(timezone.utc)
        self.audit.append({"id": len(self.audit) + 1, "at": datetime.now(timezone.utc), "actor": actor,
                           "action": action, "employee_id": employee_id, "detail": {"previous_status": previous}})
        return row

    def list_audit(self, limit=200):
        self._check()
        return list(reversed(self.audit))[:limit]


class FakeVerifier:
    """Access tokens are the account keys above; ID tokens are "id::<nonce>"."""

    def verify(self, token, audience="hr-portal"):
        if token.startswith("id::"):
            return {"nonce": token[4:], "aud": audience}
        if token not in ACCOUNTS:
            raise InvalidToken("unknown token")
        return {"email": email(token), "name": token.title(), "exp": int(time.time()) + 300,
                "realm_access": {"roles": ACCOUNTS[token][1]}}


class FakeOIDC:
    def __init__(self):
        self.next_account = "hr"
        self.last_login = None
        self.logged_out = []
        self.refresh_fails = False

    def authorize_url(self, login):
        self.last_login = login
        return f"https://idp.example/auth?state={login['state']}&code_challenge=x&code_challenge_method=S256"

    def _tokens(self, account, nonce=""):
        return {"access_token": account, "id_token": f"id::{nonce}", "refresh_token": f"rt-{account}"}

    def exchange_code(self, code, verifier):
        assert verifier == self.last_login["verifier"]
        return self._tokens(self.next_account, self.last_login["nonce"])

    def refresh(self, refresh_token):
        if self.refresh_fails:
            raise InvalidToken("user disabled")
        return self._tokens(refresh_token.removeprefix("rt-"))

    def logout(self, refresh_token):
        self.logged_out.append(refresh_token)


@pytest.fixture
def settings():
    return Settings(public_url="https://portal.example", base_path="", keycloak_internal_url="http://kc:8080",
                    realm="innovatech", client_id="hr-portal", client_secret="unused",
                    session_key=Fernet.generate_key().decode())


@pytest.fixture
def repo():
    return FakeRepo()


@pytest.fixture
def oidc():
    return FakeOIDC()


@pytest.fixture
def client(settings, repo, oidc):
    app = create_app(settings, repo, FakeVerifier(), oidc)
    # https base URL: the session cookie is Secure and would not be sent over plain http.
    return TestClient(app, base_url="https://testserver", follow_redirects=False)


def auth(account: str) -> dict:
    return {"Authorization": f"Bearer {account}"}


def sign_in(client, oidc, account: str) -> None:
    """Runs the real /login -> Keycloak -> /callback round trip against the fakes."""
    oidc.next_account = account
    client.get("/login")
    state = parse_qs(urlparse(oidc.authorize_url(oidc.last_login)).query)["state"][0]
    resp = client.get(f"/callback?state={state}&code=abc")
    assert resp.status_code == 303, resp.text
