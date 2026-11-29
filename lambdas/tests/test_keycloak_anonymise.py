import pytest

from conftest import ANNA, FakeConn, FakeHttp
from lifecycle import anonymise, common, keycloak

TOKEN = {("POST", "/auth/realms/innovatech/protocol/openid-connect/token"): (200, {"access_token": "t"})}
ADMIN = "/auth/admin/realms/innovatech"


@pytest.fixture
def db(monkeypatch, secrets):
    conn = FakeConn([ANNA])
    monkeypatch.setattr(common, "db", lambda: conn)
    return conn


def test_create_new_user_with_required_actions_and_group(monkeypatch, db):
    http = FakeHttp({**TOKEN,
                     ("POST", f"{ADMIN}/users"): (201, None),
                     ("GET", f"{ADMIN}/users?"): (200, [{"id": "u1", "enabled": True}]),
                     ("GET", f"{ADMIN}/group-by-path/hr"): (200, {"id": "g-hr"}),
                     ("PUT", f"{ADMIN}/users/u1/groups/g-hr"): (204, None)})
    monkeypatch.setattr(common, "http", http)
    assert keycloak.handler({"action": "create", "employee_id": 42}) == {"user_created": True}
    body = http.called("POST", f"{ADMIN}/users")[0][2]
    assert body["username"] == body["email"] == "anna.devries@innovatech.test"
    assert body["requiredActions"] == ["UPDATE_PASSWORD", "CONFIGURE_TOTP"] and body["enabled"]
    assert (body["firstName"], body["lastName"]) == ("Anna", "de Vries")
    assert http.called("PUT", f"{ADMIN}/users/u1/groups/g-hr")


def test_create_again_enables_existing_user(monkeypatch, db):
    http = FakeHttp({**TOKEN,
                     ("POST", f"{ADMIN}/users"): (409, None),
                     ("GET", f"{ADMIN}/users?"): (200, [{"id": "u1", "enabled": False}]),
                     ("PUT", f"{ADMIN}/users/u1"): (204, None),
                     ("GET", f"{ADMIN}/group-by-path/hr"): (200, {"id": "g-hr"})})
    monkeypatch.setattr(common, "http", http)
    assert keycloak.handler({"action": "create", "employee_id": 42}) == {"user_created": False}
    assert http.called("PUT", f"{ADMIN}/users/u1")[0][2] == {"enabled": True}


def test_disable_ends_sessions(monkeypatch, db):
    http = FakeHttp({**TOKEN,
                     ("GET", f"{ADMIN}/users?"): (200, [{"id": "u1", "enabled": True}]),
                     ("PUT", f"{ADMIN}/users/u1"): (204, None),
                     ("POST", f"{ADMIN}/users/u1/logout"): (204, None)})
    monkeypatch.setattr(common, "http", http)
    assert keycloak.handler({"action": "disable", "employee_id": 42}) == {"user_found": True}
    assert http.called("PUT", f"{ADMIN}/users/u1")[0][2] == {"enabled": False}
    assert http.called("POST", f"{ADMIN}/users/u1/logout")


def test_disable_missing_user_is_done(monkeypatch, db):
    http = FakeHttp({**TOKEN, ("GET", f"{ADMIN}/users?"): (200, [])})
    monkeypatch.setattr(common, "http", http)
    assert keycloak.handler({"action": "disable", "employee_id": 42}) == {"user_found": False}


def test_result_holds_no_personal_data(monkeypatch, db):
    http = FakeHttp({**TOKEN, ("GET", f"{ADMIN}/users?"): (200, [])})
    monkeypatch.setattr(common, "http", http)
    out = str(keycloak.handler({"action": "disable", "employee_id": 42}))
    assert "anna" not in out.lower()


ROWS = "SELECT id, email FROM employees WHERE status = 'offboarded'"


def test_anonymise_removes_keycloak_user_and_personal_fields(monkeypatch, secrets):
    conn = FakeConn(rows={ROWS: [[7, "old.user@innovatech.test"]]})
    monkeypatch.setattr(common, "db", lambda: conn)
    http = FakeHttp({**TOKEN,
                     ("GET", f"{ADMIN}/users?"): (200, [{"id": "u7"}]),
                     ("DELETE", f"{ADMIN}/users/u7"): (204, None)})
    monkeypatch.setattr(common, "http", http)
    assert anonymise.handler() == {"anonymised": 1, "ids": [7]}
    update = conn.sql("UPDATE employees SET name = 'Anonymised'")[0]
    assert update == {"e": "anonymised-7@invalid", "id": 7}
    assert conn.sql("INSERT INTO audit_log")[0]["act"] == "employee.anonymised"
    assert conn.sql(ROWS)[0] == {"d": 30, "m": "anonymised-%"}


def test_anonymise_keeps_row_when_keycloak_fails(monkeypatch, secrets):
    conn = FakeConn(rows={ROWS: [[7, "old.user@innovatech.test"]]})
    monkeypatch.setattr(common, "db", lambda: conn)
    monkeypatch.setattr(common, "http", FakeHttp({**TOKEN, ("GET", f"{ADMIN}/users?"): (403, None)}))
    assert anonymise.handler() == {"anonymised": 0, "ids": []}
    assert not conn.sql("UPDATE employees")


def test_anonymise_nothing_to_do_needs_no_keycloak(monkeypatch, secrets):
    monkeypatch.setattr(common, "db", lambda: FakeConn())
    monkeypatch.setattr(common, "http", FakeHttp({}))
    assert anonymise.handler() == {"anonymised": 0}
