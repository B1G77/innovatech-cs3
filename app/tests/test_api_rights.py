"""The rights matrix of Architecture Design §5.4 / FR-14, through the JSON API."""
import pytest

from tests.conftest import auth

ALLOWED, BLOCKED = "allowed", "blocked"
NEW = {"name": "Nina New", "email": "nina.new@innovatech.test", "department": "Finance", "role": "finance"}


def outcome(status: int) -> str:
    assert status in (200, 201, 403), status
    return BLOCKED if status == 403 else ALLOWED


@pytest.mark.parametrize("account,expected", [
    ("hr", ALLOWED), ("developer", BLOCKED), ("finance", BLOCKED), ("it", ALLOWED)])
def test_list_employees(client, account, expected):
    assert outcome(client.get("/api/employees", headers=auth(account)).status_code) == expected


@pytest.mark.parametrize("account", ["hr", "developer", "finance", "it"])
def test_everyone_reads_own_record(client, repo, account):
    own = repo.id_of(account)
    assert client.get(f"/api/employees/{own}", headers=auth(account)).status_code == 200
    me = client.get("/api/me", headers=auth(account)).json()
    assert me["employee"]["id"] == own


@pytest.mark.parametrize("account,expected", [
    ("hr", ALLOWED), ("developer", BLOCKED), ("finance", BLOCKED), ("it", ALLOWED)])
def test_read_other_record(client, repo, account, expected):
    other = repo.id_of("hr" if account != "hr" else "finance")
    assert outcome(client.get(f"/api/employees/{other}", headers=auth(account)).status_code) == expected


def test_unknown_id_is_404_for_hr_but_403_for_employee(client):
    assert client.get("/api/employees/999", headers=auth("hr")).status_code == 404
    assert client.get("/api/employees/999", headers=auth("developer")).status_code == 403


@pytest.mark.parametrize("account,expected", [
    ("hr", ALLOWED), ("developer", BLOCKED), ("finance", BLOCKED), ("it", ALLOWED)])
def test_onboard(client, repo, account, expected):
    resp = client.post("/api/employees", headers=auth(account), json=NEW)
    assert outcome(resp.status_code) == expected
    if expected == ALLOWED:
        assert resp.status_code == 201
        assert resp.json()["status"] == "onboarding"
        assert repo.audit[-1]["action"] == "onboard.requested"
        assert repo.audit[-1]["actor"] == f"test-{'hr' if account == 'hr' else 'it'}@innovatech.test"
    else:
        assert repo.audit == []


@pytest.mark.parametrize("account,expected", [
    ("hr", ALLOWED), ("developer", BLOCKED), ("finance", BLOCKED), ("it", ALLOWED)])
def test_offboard(client, repo, account, expected):
    target = repo.id_of("finance" if account != "finance" else "developer")
    resp = client.post(f"/api/employees/{target}/offboard", headers=auth(account))
    assert outcome(resp.status_code) == expected
    assert repo.employees[target]["status"] == ("offboarding" if expected == ALLOWED else "active")
    if expected == ALLOWED:
        assert repo.audit[-1]["action"] == "offboard.requested"


@pytest.mark.parametrize("account,expected", [
    ("hr", BLOCKED), ("developer", BLOCKED), ("finance", BLOCKED), ("it", ALLOWED)])
def test_audit_log(client, account, expected):
    assert outcome(client.get("/api/audit", headers=auth(account)).status_code) == expected


def test_no_token_is_401(client):
    resp = client.get("/api/employees")
    assert resp.status_code == 401
    assert resp.headers["www-authenticate"] == "Bearer"


def test_bad_token_is_401(client):
    assert client.get("/api/me", headers=auth("forged")).status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Basic abc"}).status_code == 401


@pytest.mark.parametrize("path", ["/api/me", "/api/employees", "/api/audit"])
def test_user_without_portal_role_is_403(client, path):
    assert client.get(path, headers=auth("norole")).status_code == 403


@pytest.mark.parametrize("path", ["/api/me", "/api/employees", "/api/audit"])
def test_inactive_employee_is_403_even_with_valid_token(client, path):
    """Offboarding takes effect at once, without waiting for the token to expire (NFR-12)."""
    assert client.get(path, headers=auth("inactive")).status_code == 403


def test_offboarded_user_loses_access_on_next_request(client, repo):
    assert client.get("/api/me", headers=auth("finance")).status_code == 200
    client.post(f"/api/employees/{repo.id_of('finance')}/offboard", headers=auth("hr"))
    assert client.get("/api/me", headers=auth("finance")).status_code == 403


def test_onboard_validation_runs_after_rights(client):
    assert client.post("/api/employees", headers=auth("developer"), json={}).status_code == 403
    assert client.post("/api/employees", headers=auth("developer"), content=b"x").status_code == 403
    assert client.post("/api/employees", headers=auth("hr"), json={}).status_code == 422
    assert client.post("/api/employees", headers=auth("hr"), content=b"x").status_code == 422
    bad = dict(NEW, role="ceo")
    assert client.post("/api/employees", headers=auth("hr"), json=bad).status_code == 422
    extra = dict(NEW, status="active")  # the caller may not choose the status
    assert client.post("/api/employees", headers=auth("hr"), json=extra).status_code == 422


def test_onboard_duplicate_email_is_409(client):
    assert client.post("/api/employees", headers=auth("hr"), json=NEW).status_code == 201
    dup = dict(NEW, email=NEW["email"].upper())
    assert client.post("/api/employees", headers=auth("hr"), json=dup).status_code == 409


def test_offboard_twice_is_409_and_unknown_is_404(client, repo):
    target = repo.id_of("developer")
    assert client.post(f"/api/employees/{target}/offboard", headers=auth("hr")).status_code == 200
    assert client.post(f"/api/employees/{target}/offboard", headers=auth("hr")).status_code == 409
    assert client.post("/api/employees/999/offboard", headers=auth("hr")).status_code == 404


def test_database_down_is_503(client, repo):
    repo.down = True
    assert client.get("/api/me", headers=auth("hr")).status_code == 503


@pytest.mark.parametrize("account,expected", [
    ("hr", ALLOWED), ("developer", BLOCKED), ("finance", BLOCKED), ("it", ALLOWED)])
def test_retry_failed_onboarding(client, repo, account, expected):
    target = repo.id_of("norole")
    repo.employees[target]["status"] = "failed"
    repo.audit.append({"id": len(repo.audit) + 1, "actor": "lifecycle", "action": "onboard.failed",
                       "employee_id": target, "detail": {}})
    before = repo.employees[target]["updated_at"]
    resp = client.post(f"/api/employees/{target}/retry", headers=auth(account))
    assert outcome(resp.status_code) == expected
    if expected == ALLOWED:
        assert repo.employees[target]["status"] == "onboarding"
        # The lifecycle poller names its workflow run after updated_at, so it must move.
        assert repo.employees[target]["updated_at"] > before
        assert repo.audit[-1]["action"] == "onboard.requested"
    else:
        assert repo.employees[target]["status"] == "failed"


def test_retry_failed_offboarding_stays_offboarding(client, repo):
    # A leaver whose offboarding failed must not be onboarded again by a retry.
    target = repo.id_of("norole")
    repo.employees[target]["status"] = "failed"
    repo.audit.append({"id": len(repo.audit) + 1, "actor": "lifecycle", "action": "offboard.failed",
                       "employee_id": target, "detail": {}})
    assert client.post(f"/api/employees/{target}/retry", headers=auth("hr")).status_code == 200
    assert repo.employees[target]["status"] == "offboarding"
    assert repo.audit[-1]["action"] == "offboard.requested"


def test_retry_without_failure_record_is_refused(client, repo):
    # Unknown direction: neither workflow is restarted.
    target = repo.id_of("norole")
    repo.employees[target]["status"] = "failed"
    assert client.post(f"/api/employees/{target}/retry", headers=auth("hr")).status_code == 409
    assert repo.employees[target]["status"] == "failed"


def test_retry_needs_failed_status(client, repo):
    assert client.post(f"/api/employees/{repo.id_of('finance')}/retry", headers=auth("hr")).status_code == 409
    assert client.post("/api/employees/999/retry", headers=auth("hr")).status_code == 404


def test_offboard_moves_updated_at(client, repo):
    target = repo.id_of("finance")
    before = repo.employees[target]["updated_at"]
    client.post(f"/api/employees/{target}/offboard", headers=auth("hr"))
    assert repo.employees[target]["updated_at"] > before
