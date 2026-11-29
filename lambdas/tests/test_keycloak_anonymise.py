import json

import pytest

from conftest import ANNA, FakeConn, FakeHttp, fake_client
from lifecycle import anonymise, common, keycloak

TOKEN = {("POST", "/auth/realms/innovatech/protocol/openid-connect/token"): (200, {"access_token": "t"})}
ADMIN = "/auth/admin/realms/innovatech"


GROUPS = {("GET", f"{ADMIN}/groups?"): (200, [{"id": "g-hr2", "name": "hr-old"}, {"id": "g-hr", "name": "hr"}])}


@pytest.fixture
def db(monkeypatch, secrets):
    conn = FakeConn([ANNA])
    monkeypatch.setattr(common, "db", lambda: conn)
    return conn


@pytest.fixture
def sm(aws):
    """Fake Secrets Manager that keeps the initial-password secrets in a dict."""
    store = {}
    client = fake_client()
    client.exceptions.ResourceExistsException = type("ResourceExistsException", (Exception,), {})

    def create_secret(Name, SecretString, Description):
        if Name in store:
            raise client.exceptions.ResourceExistsException()
        store[Name] = SecretString

    def put_secret_value(SecretId, SecretString):
        store[SecretId] = SecretString

    def delete_secret(SecretId, ForceDeleteWithoutRecovery):
        if SecretId not in store:
            raise client.exceptions.ResourceNotFoundException()
        del store[SecretId]

    client.create_secret, client.put_secret_value, client.delete_secret = create_secret, put_secret_value, delete_secret
    client.store = store
    aws["secretsmanager"] = client
    return client


def test_create_new_user_with_required_actions_and_group(monkeypatch, db, sm):
    http = FakeHttp({**TOKEN, **GROUPS,
                     ("POST", f"{ADMIN}/users"): (201, None),
                     ("GET", f"{ADMIN}/users?"): (200, [{"id": "u1", "enabled": True,
                                                         "requiredActions": ["UPDATE_PASSWORD", "CONFIGURE_TOTP"]}]),
                     ("PUT", f"{ADMIN}/users/u1/groups/g-hr"): (204, None),
                     ("PUT", f"{ADMIN}/users/u1/reset-password"): (204, None)})
    monkeypatch.setattr(common, "http", http)
    out = keycloak.handler({"action": "create", "employee_id": 42})
    assert out == {"user_created": True, "initial_password_stored": True}
    body = http.called("POST", f"{ADMIN}/users")[0][2]
    assert body["username"] == body["email"] == "anna.devries@innovatech.test"
    assert body["requiredActions"] == ["UPDATE_PASSWORD", "CONFIGURE_TOTP"] and body["enabled"]
    assert (body["firstName"], body["lastName"]) == ("Anna", "de Vries")
    assert http.called("PUT", f"{ADMIN}/users/u1/groups/g-hr")
    reset = http.called("PUT", f"{ADMIN}/users/u1/reset-password")[0][2]
    assert reset["temporary"] is True and len(reset["value"]) == 24
    stored = json.loads(sm.store["innovatech-cs3/initial-password/42"])
    assert stored == {"password": reset["value"]}  # no e-mail in the secret
    assert "value" not in str(out)  # the password never enters the execution history


def test_create_again_enables_existing_user_and_keeps_chosen_password(monkeypatch, db, sm):
    http = FakeHttp({**TOKEN, **GROUPS,
                     ("POST", f"{ADMIN}/users"): (409, None),
                     ("GET", f"{ADMIN}/users?"): (200, [{"id": "u1", "enabled": False, "requiredActions": []}]),
                     ("PUT", f"{ADMIN}/users/u1"): (204, None)})
    monkeypatch.setattr(common, "http", http)
    out = keycloak.handler({"action": "create", "employee_id": 42})
    assert out == {"user_created": False, "initial_password_stored": False}
    assert http.called("PUT", f"{ADMIN}/users/u1")[0][2] == {"enabled": True}
    assert not http.called("PUT", f"{ADMIN}/users/u1/reset-password") and sm.store == {}


def test_missing_group_fails(monkeypatch, db, sm):
    http = FakeHttp({**TOKEN,
                     ("POST", f"{ADMIN}/users"): (201, None),
                     ("GET", f"{ADMIN}/users?"): (200, [{"id": "u1", "enabled": True}]),
                     ("GET", f"{ADMIN}/groups?"): (200, [])})
    monkeypatch.setattr(common, "http", http)
    with pytest.raises(common.WorkflowError):
        keycloak.handler({"action": "create", "employee_id": 42})


def test_temporary_password_has_every_class():
    for _ in range(50):
        pw = keycloak.temporary_password()
        assert len(pw) == 24 and any(c.islower() for c in pw) and any(c.isupper() for c in pw)
        assert any(c.isdigit() for c in pw) and any(c in "-_.!" for c in pw)


def test_disable_ends_sessions(monkeypatch, db, sm):
    sm.store["innovatech-cs3/initial-password/42"] = "{}"
    http = FakeHttp({**TOKEN,
                     ("GET", f"{ADMIN}/users?"): (200, [{"id": "u1", "enabled": True}]),
                     ("PUT", f"{ADMIN}/users/u1"): (204, None),
                     ("POST", f"{ADMIN}/users/u1/logout"): (204, None)})
    monkeypatch.setattr(common, "http", http)
    assert keycloak.handler({"action": "disable", "employee_id": 42}) == {"user_found": True}
    assert http.called("PUT", f"{ADMIN}/users/u1")[0][2] == {"enabled": False}
    assert http.called("POST", f"{ADMIN}/users/u1/logout")
    assert sm.store == {}  # the first-login password goes at offboarding


def test_disable_missing_user_is_done(monkeypatch, db, sm):
    http = FakeHttp({**TOKEN, ("GET", f"{ADMIN}/users?"): (200, [])})
    monkeypatch.setattr(common, "http", http)
    assert keycloak.handler({"action": "disable", "employee_id": 42}) == {"user_found": False}


def test_result_holds_no_personal_data(monkeypatch, db, sm):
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
    assert conn.sql(ROWS)[0] == {"d": 30, "m": "anonymised-%@invalid"}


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
