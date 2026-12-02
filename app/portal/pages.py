"""Server-rendered pages and the backend-for-frontend login. The browser holds one encrypted
cookie; the tokens never reach JavaScript (there is none)."""
import hmac
import secrets
import time
from datetime import timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError

from . import rights
from .api import Principal, load_principal, offboard, onboard, retry_onboarding
from .auth import Identity, InvalidToken, identity_from_claims, new_login_state
from .db import OFFBOARDABLE, Conflict, NotFound

router = APIRouter()

LOGIN_COOKIE_MAX_AGE = 600
NOTICES = {  # fixed texts: the query string only selects one, it is never echoed
    "onboarded": "Onboarding requested. The workflow creates the account and the workstation.",
    "offboarded": "Offboarding requested. Access ends within five minutes.",
    "retried": "Onboarding restarted. The workflow runs again from the start.",
    "retried_offboard": "Offboarding restarted. The workflow runs again from the start.",
}
# What each status means for HR, in plain words. The portal sees only the status, not the
# workflow step, so the texts describe the stage.
STATUS_TEXT = {
    "onboarding": "Creating the login, the workstation and the desktop",
    "active": "Can sign in and work",
    "offboarding": "Removing access and archiving the work files",
    "offboarded": "Access removed",
    "failed": "The workflow stopped: press Retry, or ask IT if it fails again",
}
COUNTERS = (("active", "Active"), ("onboarding", "Being onboarded"),
            ("offboarding", "Being offboarded"), ("failed", "Need attention"))


class LoginRequired(Exception):
    pass


def url(request: Request, path: str) -> str:
    return request.app.state.settings.base_path + path


def render(request: Request, template: str, status_code: int = 200, **context) -> HTMLResponse:
    return request.app.state.templates.TemplateResponse(request, template, context, status_code=status_code)


def redirect(request: Request, path: str) -> RedirectResponse:
    return RedirectResponse(url(request, path), status_code=303)


def session_from_tokens(request: Request, tokens: dict, csrf: str) -> dict:
    claims = request.app.state.verifier.verify(tokens["access_token"])
    ident = identity_from_claims(claims)
    return {
        "email": ident.email,
        "name": ident.name,
        "roles": sorted(ident.roles),
        "exp": claims["exp"],
        "rt": tokens["refresh_token"],
        "csrf": csrf,
    }


def session_principal(request: Request) -> tuple[Principal, dict]:
    """The page equivalent of the bearer check. When the 5-minute access token has expired, the
    refresh token gets a new one; that fails as soon as Keycloak disables the user."""
    st = request.app.state
    data = st.codec.load(request.cookies.get(st.settings.cookie_name), st.settings.session_max_age)
    if not data:
        raise LoginRequired
    if data["exp"] <= time.time():
        try:
            data = session_from_tokens(request, st.oidc.refresh(data["rt"]), data["csrf"])
        except InvalidToken:
            raise LoginRequired from None
        request.state.new_session = data  # written to the cookie by the middleware in main.py
    identity = Identity(data["email"], data["name"], frozenset(data["roles"]))
    return load_principal(st.repo, identity), data


def check_csrf(session: dict, form_token: str | None) -> None:
    if not form_token or not hmac.compare_digest(session["csrf"], str(form_token)):
        raise HTTPException(400, "the form has expired; reload the page")


@router.get("/healthz", include_in_schema=False)
def healthz() -> dict:
    # Process health only: hr-test has no database, and a database outage must not make
    # Kubernetes restart healthy pods.
    return {"status": "ok"}


@router.get("/")
def home(request: Request, notice: str | None = None):
    try:
        p, session = session_principal(request)
    except LoginRequired:
        return render(request, "landing.html")
    employees = request.app.state.repo.list_employees() if rights.can_list_employees(p.roles) else None
    if employees is not None:  # the test accounts of verify.sh stay in the API, not on the HR page
        hidden = request.app.state.settings.hidden_accounts
        employees = [e for e in employees if e["email"].lower() not in hidden]
    counters, since = None, {}
    if employees is not None:
        counters = [(label, sum(e["status"] == status for e in employees), status) for status, label in COUNTERS]
        # Offboarded rows get no time: the GDPR anonymisation rewrites updated_at later.
        since = {e["id"]: e["updated_at"].astimezone(timezone.utc).strftime("%d %b %H:%M")
                 for e in employees if e["status"] != "offboarded"}
    return render(
        request,
        "home.html",
        p=p,
        csrf=session["csrf"],
        employees=employees,
        counters=counters,
        since=since,
        status_text=STATUS_TEXT,
        notice=NOTICES.get(notice or ""),
        can_change=rights.can_change_employees(p.roles),
        can_audit=rights.can_read_audit(p.roles),
        offboardable=OFFBOARDABLE,
    )


@router.get("/employees/new")
def new_employee(request: Request):
    p, session = session_principal(request)
    if not rights.can_change_employees(p.roles):
        raise HTTPException(403, "onboarding needs hr-admin or it-admin")
    return render(request, "onboard.html", p=p, csrf=session["csrf"], values={}, errors=[])


@router.post("/employees")
async def create_employee(request: Request):
    p, session = session_principal(request)
    form = await request.form()
    check_csrf(session, form.get("csrf"))
    values = {k: str(form.get(k, "")) for k in ("name", "email", "department", "role")}
    try:
        onboard(request.app.state.repo, p, values)
    except ValidationError as exc:
        errors = [f"{'/'.join(map(str, e['loc'])) or 'form'}: {e['msg']}" for e in exc.errors()]
        return render(request, "onboard.html", 422, p=p, csrf=session["csrf"], values=values, errors=errors)
    except Conflict as exc:
        return render(request, "onboard.html", 409, p=p, csrf=session["csrf"], values=values, errors=[str(exc)])
    return redirect(request, "/?notice=onboarded")


async def change_status(request: Request, employee_id: int, action, notice: str):
    p, session = session_principal(request)
    form = await request.form()
    check_csrf(session, form.get("csrf"))
    try:
        row = action(request.app.state.repo, p, employee_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from None
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from None
    if callable(notice):  # the notice depends on what the action did
        notice = notice(row)
    return redirect(request, f"/?notice={notice}")


@router.get("/employees/{employee_id}/offboard")
def confirm_offboard(request: Request, employee_id: int):
    """Offboarding cannot be undone, so the list button opens this question first. The POST below
    stays the only route that changes anything."""
    p, session = session_principal(request)
    if not rights.can_change_employees(p.roles):
        raise HTTPException(403, "offboarding needs hr-admin or it-admin")
    target = request.app.state.repo.get_employee(employee_id)
    if target is None:
        raise HTTPException(404, "no such employee")
    if target["status"] not in OFFBOARDABLE or target["id"] == p.own_id:
        raise HTTPException(409, f"this employee cannot be offboarded now (status {target['status']})")
    return render(request, "offboard.html", p=p, csrf=session["csrf"], target=target)


@router.post("/employees/{employee_id}/offboard")
async def offboard_employee(request: Request, employee_id: int):
    return await change_status(request, employee_id, offboard, "offboarded")


@router.post("/employees/{employee_id}/retry")
async def retry_employee(request: Request, employee_id: int):
    return await change_status(request, employee_id, retry_onboarding,
                               lambda row: "retried_offboard" if row["status"] == "offboarding" else "retried")


@router.get("/audit")
def audit(request: Request):
    p, session = session_principal(request)
    if not rights.can_read_audit(p.roles):
        raise HTTPException(403, "the audit log needs it-admin")
    return render(request, "audit.html", p=p, csrf=session["csrf"], rows=request.app.state.repo.list_audit())


@router.get("/login")
def login(request: Request):
    st = request.app.state
    state = new_login_state()
    resp = RedirectResponse(st.oidc.authorize_url(state), status_code=303)
    resp.set_cookie(
        st.settings.cookie_name + "_login",
        st.codec.dump(state),
        max_age=LOGIN_COOKIE_MAX_AGE,
        path=st.settings.cookie_path,
        secure=st.settings.cookie_secure,
        httponly=True,
        samesite="lax",  # sent on the top-level redirect back from Keycloak
    )
    return resp


@router.get("/callback")
def callback(request: Request, state: str = "", code: str = "", error: str = ""):
    st = request.app.state
    login_state = st.codec.load(request.cookies.get(st.settings.cookie_name + "_login"), LOGIN_COOKIE_MAX_AGE)
    if error or not code or not login_state or not hmac.compare_digest(login_state["state"], state):
        raise HTTPException(400, "the sign-in did not complete; start again")
    try:
        tokens = st.oidc.exchange_code(code, login_state["verifier"])
        id_claims = st.verifier.verify(tokens["id_token"], audience=st.settings.client_id)
        if not hmac.compare_digest(id_claims.get("nonce", ""), login_state["nonce"]):
            raise InvalidToken("nonce mismatch")
        session = session_from_tokens(request, tokens, secrets.token_urlsafe(24))
    except (InvalidToken, KeyError):
        raise HTTPException(401, "the sign-in could not be verified; start again") from None
    request.state.new_session = session
    resp = redirect(request, "/")
    resp.delete_cookie(st.settings.cookie_name + "_login", path=st.settings.cookie_path)
    return resp


@router.post("/logout")
async def logout(request: Request):
    st = request.app.state
    data = st.codec.load(request.cookies.get(st.settings.cookie_name), st.settings.session_max_age)
    if data:
        form = await request.form()
        check_csrf(data, form.get("csrf"))
        st.oidc.logout(data["rt"])
    resp = redirect(request, "/")
    resp.delete_cookie(st.settings.cookie_name, path=st.settings.cookie_path)
    return resp
