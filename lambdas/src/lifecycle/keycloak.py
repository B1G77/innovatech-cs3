"""Keycloak user for an employee, through the admin REST API with the `lifecycle` client.

Event: {"action": "create" | "disable", "employee_id": 42}
- create: user name = e-mail, in the group of the role, enabled, must set a password and TOTP at the
  first login. Running it twice is safe: an existing user is enabled and put in the group.
- disable: user disabled and every session ended. A missing user counts as done.
The e-mail is read from the database here, so it never enters the Step Functions execution history.

First login: the realm has no mail server, so a new user gets a random temporary password. It goes
to Secrets Manager (innovatech-cs3/initial-password/<id>), where an IT admin reads it and hands it
to the employee; Keycloak makes the employee replace it at the first login. Offboarding deletes it.
"""
import json
import os
import secrets as pysecrets
import string
import urllib.parse

import boto3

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
        # Keycloak stores user names in lower case.
        q = urllib.parse.urlencode({"username": username.lower(), "exact": "true"})
        _, users = self.call("GET", f"/users?{q}")
        return users[0] if users else None

    def group_id(self, role):
        q = urllib.parse.urlencode({"search": role, "exact": "true"})
        _, groups = self.call("GET", f"/groups?{q}")
        for group in groups or []:
            if group["name"] == role:
                return group["id"]
        raise common.WorkflowError(f"Keycloak group {role} not found")


def password_secret(employee_id):
    return f"innovatech-cs3/initial-password/{int(employee_id)}"


def temporary_password():
    """24 random characters with every character class, so any usual password policy accepts it."""
    rng = pysecrets.SystemRandom()
    classes = [string.ascii_lowercase, string.ascii_uppercase, string.digits, "-_.!"]
    chars = [rng.choice(c) for c in classes] + [rng.choice("".join(classes)) for _ in range(20)]
    rng.shuffle(chars)
    return "".join(chars)


def store_password(employee_id, password):
    sm = boto3.client("secretsmanager")
    value = json.dumps({"password": password})  # the employee id is in the name; no e-mail stored
    try:
        sm.create_secret(Name=password_secret(employee_id), SecretString=value,
                         Description="Temporary first-login password; replaced at the first login")
    except sm.exceptions.ResourceExistsException:
        sm.put_secret_value(SecretId=password_secret(employee_id), SecretString=value)


def delete_password(employee_id):
    sm = boto3.client("secretsmanager")
    try:
        sm.delete_secret(SecretId=password_secret(employee_id), ForceDeleteWithoutRecovery=True)
    except sm.exceptions.ResourceNotFoundException:
        pass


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
    # Only a user who never logged in gets a (new) temporary password; a re-run after a failure
    # must not reset the password of someone who already chose their own.
    issued = "UPDATE_PASSWORD" in user.get("requiredActions", [])
    if issued:
        password = temporary_password()
        kc.call("PUT", f"/users/{user['id']}/reset-password",
                body={"type": "password", "value": password, "temporary": True})
        store_password(emp["id"], password)
    return {"user_created": status == 201, "initial_password_stored": issued}


def disable(kc, emp):
    delete_password(emp["id"])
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
