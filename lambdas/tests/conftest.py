"""Test doubles: a fake database connection, fake AWS clients and a scripted HTTP server.

No test reaches AWS, Keycloak, Guacamole or PostgreSQL. Persons are invented (innovatech.test).
"""
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from lifecycle import common  # noqa: E402

os.environ.update({
    "IDENTITY_SECRET": "innovatech-cs3/identity",
    "GUACAMOLE_SECRET": "innovatech-cs3/guacamole",
    "DB_HOST": "db.example.internal",
    "KEYCLOAK_URL": "http://10.50.10.10/auth",
    "GUACAMOLE_URL": "http://10.50.10.10/desktop",
    "ONBOARD_ARN": "arn:aws:states:eu-central-1:111111111111:stateMachine:innovatech-cs3-onboard",
    "OFFBOARD_ARN": "arn:aws:states:eu-central-1:111111111111:stateMachine:innovatech-cs3-offboard",
})

ANNA = {"id": 42, "name": "Anna de Vries", "email": "anna.devries@innovatech.test", "role": "hr", "status": "onboarding"}


class FakeConn:
    """Answers SELECTs from a list of rows per query prefix and records every statement."""

    def __init__(self, employees=(), rows=None):
        self.employees = {e["id"]: dict(e) for e in employees}
        self.rows = rows or {}
        self.statements = []
        self.closed = False

    def run(self, sql, **params):
        self.statements.append((sql, params))
        if sql.startswith("SELECT id, name, email, role, status FROM employees"):
            e = self.employees.get(params["id"])
            return [[e["id"], e["name"], e["email"], e["role"], e["status"]]] if e else []
        if sql.startswith("UPDATE employees SET status"):
            self.employees[params["id"]]["status"] = params["s"]
        for prefix, result in self.rows.items():
            if sql.startswith(prefix):
                return result
        return []

    def sql(self, start):
        return [p for s, p in self.statements if s.startswith(start)]

    def close(self):
        self.closed = True


class FakeHttp:
    """Scripted HTTP: routes (method, path-prefix) to (status, body) and records each call."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, method, url, body=None, form=None, headers=None, ok=(200, 201, 204), timeout=15):
        path = url.split("10.50.10.10", 1)[1]
        self.calls.append((method, path, body))
        for (m, prefix), (status, resp) in self.routes.items():
            if m == method and path.startswith(prefix):
                if status not in ok:
                    raise common.WorkflowError(f"{method} {path}: HTTP {status}")
                return status, resp
        raise AssertionError(f"unexpected call {method} {path}")

    def called(self, method, prefix):
        return [c for c in self.calls if c[0] == method and c[1].startswith(prefix)]


def fake_client(**methods):
    """An object with the given methods and an `exceptions` namespace of fresh exception classes."""
    names = ["ExecutionAlreadyExists", "InvocationDoesNotExist", "InvalidInstanceId", "ResourceNotFoundException"]
    client = types.SimpleNamespace(**methods)
    client.exceptions = types.SimpleNamespace(**{n: type(n, (Exception,), {}) for n in names})
    return client


@pytest.fixture
def aws(monkeypatch):
    """Register fake clients per service: aws["ssm"] = fake_client(...)."""
    clients = {}
    monkeypatch.setattr("boto3.client", lambda service, *a, **k: clients[service])
    return clients


@pytest.fixture
def secrets(monkeypatch):
    values = {
        "innovatech-cs3/identity": {"hr_app_db_password": "x", "lifecycle_client_secret": "y"},
        "innovatech-cs3/guacamole": {"username": "guacadmin", "password": "z"},
    }
    monkeypatch.setattr(common, "secret", lambda name: values[name])
    return values
