"""Keycloak user for an employee, through the admin REST API with the `lifecycle` client.

Event: {"action": "create" | "disable", "employee_id": 42}
- create: user name = e-mail, in the group of the role, enabled, must set a password and TOTP at the
  first login. Running it twice is safe: an existing user is enabled and put in the group.
- disable: user disabled and every session ended. A missing user counts as done.
The e-mail is read from the database here, so it never enters the Step Functions execution history.
"""
import os
import urllib.parse

from . import common

REQUIRED_ACTIONS = ["UPDATE_PASSWORD", "CONFIGURE_TOTP"]


class Keycloak:
    def __init__(self):
        self.base = os.environ["KEYCLOAK_URL"].rstrip("/")
        self.realm = os.environ.get("KEYCLOAK_REALM", "innovatech")
        secret = common.secret(os.environ["IDENTITY_SECRET"])["lifecycle_client_secret"]
        _, token = common.http(
            "POST",
            f"{self.base}/realms/{self.realm}/protocol/openid-connect/token",
            form={"grant_type": "client_credentials", "client_id": "lifecycle", "client_secret": secret},
            ok=(200,),
        )
        self.headers = {"Authorization": f"Bearer {token['access_token']}"}

    def call(self, method, path, body=None, ok=(200, 201, 204)):
        return common.http(method, f"{self.base}/admin/realms/{self.realm}{path}", body=body,
                           headers=self.headers, ok=ok)

    def find_user(self, username):
        q = urllib.parse.urlencode({"username": username, "exact": "true"})
        _, users = self.call("GET", f"/users?{q}")
        return users[0] if users else None

    def group_id(self, role):
        _, group = self.call("GET", f"/group-by-path/{urllib.parse.quote(role)}")
        return group["id"]


def split_name(name):
    first, _, last = name.strip().partition(" ")
    return first, last or "-"  # Keycloak's user profile wants a last name


def create(kc, emp):
    first, last = split_name(emp["name"])
    status, _ = kc.call("POST", "/users", ok=(201, 409), body={
        "username": emp["email"], "email": emp["email"], "emailVerified": True,
        "firstName": first, "lastName": last, "enabled": True,
        "requiredActions": REQUIRED_ACTIONS,
    })
    user = kc.find_user(emp["email"])
    if user is None:
        raise common.WorkflowError("user not found after create")
    if status == 409 and not user.get("enabled"):
        kc.call("PUT", f"/users/{user['id']}", body={"enabled": True})
    kc.call("PUT", f"/users/{user['id']}/groups/{kc.group_id(emp['role'])}")
    return {"user_created": status == 201}


def disable(kc, emp):
    user = kc.find_user(emp["email"])
    if user is None:
        return {"user_found": False}
    kc.call("PUT", f"/users/{user['id']}", body={"enabled": False})
    kc.call("POST", f"/users/{user['id']}/logout")
    return {"user_found": True}


def delete(kc, email):
    """Used by the anonymise job: removes the disabled user and its stored personal data."""
    user = kc.find_user(email)
    if user is not None:
        kc.call("DELETE", f"/users/{user['id']}", ok=(204, 404))
    return user is not None


def handler(event, _context=None):
    action = event["action"]
    if action not in ("create", "disable"):
        raise common.WorkflowError(f"unknown action {action}")
    conn = common.db()
    try:
        emp = common.employee(conn, event["employee_id"])
    finally:
        conn.close()
    if emp["role"] not in common.ROLES:
        raise common.WorkflowError(f"unknown role {emp['role']}")
    result = (create if action == "create" else disable)(Keycloak(), emp)
    common.log.info("keycloak %s for employee %s: %s", action, emp["id"], result)
    return result
