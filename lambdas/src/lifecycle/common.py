"""Shared helpers for the lifecycle Lambdas: secrets, the HR database, HTTP calls and the audit trail.

Every function gets the same code package; each one only calls the helpers it needs, and its IAM role
only allows the AWS actions of that one function.
"""
import json
import logging
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request

import boto3

log = logging.getLogger()
log.setLevel(logging.INFO)

ACTOR = "workflow"
ROLES = ("hr", "developer", "finance", "it-admin")
_secrets = {}


class TransientError(Exception):
    """A call that may work when retried (network error, 5xx). Step Functions retries these."""


class WorkflowError(Exception):
    """A business failure: retrying gives the same answer, so the workflow fails."""


def secret(name):
    """Secrets Manager JSON secret, cached for the life of the Lambda container."""
    if name not in _secrets:
        value = boto3.client("secretsmanager").get_secret_value(SecretId=name)["SecretString"]
        _secrets[name] = json.loads(value)
    return _secrets[name]


def db():
    """Connection to database hr as hr_app, TLS with the RDS certificate checked (no plain fallback)."""
    import pg8000.native  # imported here so the tests of non-database code need no driver

    ctx = ssl.create_default_context(cafile=os.path.join(os.path.dirname(__file__), "rds-ca.pem"))
    try:
        return pg8000.native.Connection(
            user="hr_app",
            password=secret(os.environ["IDENTITY_SECRET"])["hr_app_db_password"],
            host=os.environ["DB_HOST"],
            database=os.environ.get("DB_NAME", "hr"),
            ssl_context=ctx,
            timeout=10,
        )
    except (OSError, pg8000.exceptions.InterfaceError) as e:
        raise TransientError(f"database not reachable: {type(e).__name__}") from e


def employee(conn, employee_id):
    rows = conn.run(
        "SELECT id, name, email, role, status FROM employees WHERE id = :id", id=int(employee_id)
    )
    if not rows:
        raise WorkflowError(f"employee {employee_id} not found")
    keys = ("id", "name", "email", "role", "status")
    return dict(zip(keys, rows[0]))


def audit(conn, action, employee_id, detail=None):
    conn.run(
        "INSERT INTO audit_log (actor, action, employee_id, detail) VALUES (:a, :act, :id, CAST(:d AS jsonb))",
        a=ACTOR, act=action, id=employee_id, d=json.dumps(detail or {}),
    )


def http(method, url, body=None, form=None, headers=None, ok=(200, 201, 204), timeout=15):
    """JSON over HTTP with the standard library (no extra package). Returns (status, parsed body).

    Status codes in `ok` return normally; 5xx and network errors raise TransientError; any other
    status raises WorkflowError with the status only, because response bodies may hold personal data.
    """
    headers = dict(headers or {})
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise TransientError(f"{method} {urllib.parse.urlparse(url).path}: {type(e).__name__}") from e
    if status not in ok:
        path = urllib.parse.urlparse(url).path
        if status >= 500:
            raise TransientError(f"{method} {path}: HTTP {status}")
        raise WorkflowError(f"{method} {path}: HTTP {status}")
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, None
