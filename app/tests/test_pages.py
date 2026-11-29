"""Pages, the BFF login, sessions, health and metrics."""
import time

from prometheus_client import REGISTRY

from tests.conftest import sign_in


def test_healthz_needs_no_login_or_database(client, repo):
    repo.down = True
    assert client.get("/healthz").json() == {"status": "ok"}


def test_landing_page_when_signed_out(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Sign in" in resp.text


def test_login_redirects_with_pkce(client, oidc):
    resp = client.get("/login")
    assert resp.status_code == 303
    assert "code_challenge_method=S256" in resp.headers["location"]
    assert "portal_session_login" in resp.headers["set-cookie"]


def test_callback_rejects_wrong_state(client):
    client.get("/login")
    assert client.get("/callback?state=wrong&code=abc").status_code == 400


def test_session_cookie_flags(client, oidc):
    oidc.next_account = "hr"
    client.get("/login")
    state = oidc.last_login["state"]
    cookie = client.get(f"/callback?state={state}&code=abc").headers.get_list("set-cookie")
    session = next(c for c in cookie if c.startswith("portal_session="))
    for flag in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"):
        assert flag.lower() in session.lower()


def test_hr_sees_employee_list_and_onboard_button(client, oidc):
    sign_in(client, oidc, "hr")
    page = client.get("/").text
    assert "Onboard employee" in page
    assert "test-finance@innovatech.test" in page
    assert "Audit log" not in page


def test_developer_sees_only_own_record(client, oidc):
    sign_in(client, oidc, "developer")
    page = client.get("/").text
    assert "test-developer@innovatech.test" in page
    assert "test-finance@innovatech.test" not in page
    assert client.get("/employees/new").status_code == 403
    assert client.get("/audit").status_code == 403


def test_it_admin_sees_audit_page(client, oidc):
    sign_in(client, oidc, "it")
    assert client.get("/audit").status_code == 200


def test_onboard_form_needs_csrf_token(client, oidc, repo):
    sign_in(client, oidc, "hr")
    form = {"name": "Nina", "email": "nina@innovatech.test", "department": "Finance", "role": "finance"}
    assert client.post("/employees", data=form).status_code == 400
    page = client.get("/employees/new").text
    csrf = page.split('name="csrf" value="')[1].split('"')[0]
    resp = client.post("/employees", data=dict(form, csrf=csrf))
    assert resp.status_code == 303
    assert resp.headers["location"] == "/?notice=onboarded"
    assert repo.get_employee_by_email("nina@innovatech.test")["status"] == "onboarding"


def test_onboard_form_shows_validation_errors(client, oidc):
    sign_in(client, oidc, "hr")
    csrf = client.get("/employees/new").text.split('name="csrf" value="')[1].split('"')[0]
    resp = client.post("/employees", data={"csrf": csrf, "name": "N", "email": "not-an-email",
                                           "department": "X", "role": "finance"})
    assert resp.status_code == 422
    assert "email" in resp.text


def test_expired_access_token_is_refreshed(client, oidc, settings):
    sign_in(client, oidc, "developer")
    codec = client.app.state.codec
    data = codec.load(client.cookies.get(settings.cookie_name), 3600)
    client.cookies.set(settings.cookie_name, codec.dump(dict(data, exp=int(time.time()) - 1)))
    resp = client.get("/")
    assert resp.status_code == 200
    assert "portal_session=" in resp.headers["set-cookie"]


def test_disabled_user_is_sent_to_login_when_refresh_fails(client, oidc, settings):
    sign_in(client, oidc, "developer")
    codec = client.app.state.codec
    data = codec.load(client.cookies.get(settings.cookie_name), 3600)
    client.cookies.set(settings.cookie_name, codec.dump(dict(data, exp=int(time.time()) - 1)))
    oidc.refresh_fails = True
    resp = client.get("/audit")
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login"


def test_logout_ends_keycloak_session(client, oidc):
    sign_in(client, oidc, "hr")
    csrf = client.get("/").text.split('name="csrf" value="')[1].split('"')[0]
    assert client.post("/logout", data={"csrf": csrf}).status_code == 303
    assert oidc.logged_out == ["rt-hr"]


def test_tampered_cookie_counts_as_signed_out(client, settings):
    client.cookies.set(settings.cookie_name, "not-a-valid-token")
    assert "Sign in" in client.get("/").text


def test_metrics_use_route_templates(client, repo):
    before = REGISTRY.get_sample_value(
        "portal_requests_total", {"path": "/api/employees/{employee_id}", "status": "403"}) or 0
    client.get(f"/api/employees/{repo.id_of('hr')}", headers={"Authorization": "Bearer developer"})
    after = REGISTRY.get_sample_value(
        "portal_requests_total", {"path": "/api/employees/{employee_id}", "status": "403"})
    assert after == before + 1


def test_onboard_counter(client):
    before = REGISTRY.get_sample_value("portal_onboard_requests_total") or 0
    client.post("/api/employees", headers={"Authorization": "Bearer hr"},
                json={"name": "A", "email": "a@innovatech.test", "department": "IT", "role": "it-admin"})
    assert REGISTRY.get_sample_value("portal_onboard_requests_total") == before + 1


def test_test_environment_uses_its_own_path_and_cookie(settings, repo, oidc):
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from portal.main import create_app
    from tests.conftest import FakeVerifier

    test_settings = replace(settings, base_path="/test")
    assert test_settings.redirect_uri == "https://portal.example/test/callback"
    c = TestClient(create_app(test_settings, repo, FakeVerifier(), oidc), base_url="https://testserver",
                   follow_redirects=False)
    resp = c.get("/login")  # Traefik strips /test before the request reaches the portal
    assert "portal_session_test_login" in resp.headers["set-cookie"]
    assert "Path=/test" in resp.headers["set-cookie"]
    assert 'href="/test/static/style.css"' in c.get("/").text


def test_hr_retries_failed_onboarding_from_the_list(client, oidc, repo):
    target = repo.id_of("norole")
    repo.employees[target]["status"] = "failed"
    repo.audit.append({"id": len(repo.audit) + 1, "actor": "lifecycle", "action": "onboard.failed",
                       "employee_id": target, "detail": {}})
    sign_in(client, oidc, "hr")
    page = client.get("/").text
    assert f"/employees/{target}/retry" in page
    csrf = page.split('name="csrf" value="')[1].split('"')[0]
    resp = client.post(f"/employees/{target}/retry", data={"csrf": csrf})
    assert resp.headers["location"] == "/?notice=retried"
    assert repo.employees[target]["status"] == "onboarding"


def test_log_lines_are_json():
    import json
    import logging

    from portal.logs import JsonFormatter

    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, "GET %s", ("/healthz",), None)
    line = json.loads(JsonFormatter().format(record))
    assert line["level"] == "info" and line["msg"] == "GET /healthz" and line["logger"] == "uvicorn.access"
