"""JSON API for scripts and tests. Every call needs a Keycloak bearer token (NFR-01), and every
call checks the caller's employee row is active, so an offboarded user is refused at once even
while an old token is still valid."""
from dataclasses import dataclass
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from . import metrics, rights
from .auth import Identity, InvalidToken, identity_from_claims
from .db import Conflict, NotFound, Repository

router = APIRouter(prefix="/api")

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


@dataclass(frozen=True)
class Principal:
    identity: Identity
    employee: dict

    @property
    def roles(self) -> frozenset:
        return self.identity.roles

    @property
    def own_id(self) -> int:
        return self.employee["id"]


def load_principal(repo: Repository, identity: Identity) -> Principal:
    if not identity.roles:
        raise HTTPException(403, "no portal role")
    employee = repo.get_employee_by_email(identity.email)
    if employee is None or employee["status"] != "active":
        raise HTTPException(403, "employee is not active")
    return Principal(identity, employee)


def bearer_principal(request: Request) -> Principal:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "bearer token required", headers={"WWW-Authenticate": "Bearer"})
    try:
        identity = identity_from_claims(request.app.state.verifier.verify(token))
    except InvalidToken:
        raise HTTPException(401, "invalid token", headers={"WWW-Authenticate": "Bearer"}) from None
    return load_principal(request.app.state.repo, identity)


class OnboardRequest(BaseModel):
    """The six fields of the case (GDPR minimisation): status and id are set by the system."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    department: str = Field(min_length=1, max_length=100)
    role: Literal["hr", "developer", "finance", "it-admin"]

    @field_validator("email")
    @classmethod
    def lower_email(cls, value: str) -> str:
        return value.lower()


def onboard(repo: Repository, principal: Principal, data: dict) -> dict:
    """Shared by the API and the form. Rights first, then validation, so a caller without the
    right learns nothing about the input rules. Raises HTTPException, ValidationError, Conflict."""
    if not rights.can_change_employees(principal.roles):
        raise HTTPException(403, "onboarding needs hr-admin or it-admin")
    req = OnboardRequest.model_validate(data)
    row = repo.create_employee(req.name, req.email, req.department, req.role, actor=principal.identity.email)
    metrics.ONBOARD.inc()
    return row


def offboard(repo: Repository, principal: Principal, employee_id: int) -> dict:
    if not rights.can_change_employees(principal.roles):
        raise HTTPException(403, "offboarding needs hr-admin or it-admin")
    if employee_id == principal.own_id:  # an administrator never removes their own access
        raise Conflict("you cannot offboard yourself")
    row = repo.request_offboard(employee_id, actor=principal.identity.email)
    metrics.OFFBOARD.inc()
    return row


def retry_onboarding(repo: Repository, principal: Principal, employee_id: int) -> dict:
    if not rights.can_change_employees(principal.roles):
        raise HTTPException(403, "onboarding needs hr-admin or it-admin")
    row = repo.request_retry(employee_id, actor=principal.identity.email)
    (metrics.OFFBOARD if row["status"] == "offboarding" else metrics.ONBOARD).inc()
    return row


@router.get("/me")
def me(request: Request) -> dict:
    p = bearer_principal(request)
    return {"employee": p.employee, "roles": sorted(p.roles)}


@router.get("/employees")
def list_employees(request: Request) -> list[dict]:
    p = bearer_principal(request)
    if not rights.can_list_employees(p.roles):
        raise HTTPException(403, "listing employees needs hr-admin or it-admin")
    return request.app.state.repo.list_employees()


@router.get("/employees/{employee_id}")
def get_employee(request: Request, employee_id: int) -> dict:
    p = bearer_principal(request)
    # Checked before the lookup, so an employee cannot probe which ids exist.
    if not rights.can_read_employee(p.roles, p.own_id, employee_id):
        raise HTTPException(403, "employees may read their own record only")
    row = request.app.state.repo.get_employee(employee_id)
    if row is None:
        raise HTTPException(404, "no such employee")
    return row


@router.post("/employees", status_code=201)
async def create_employee(request: Request) -> dict:
    p = bearer_principal(request)
    try:
        data = await request.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        # Same order as onboard(): no right, no hint about the expected body.
        if not rights.can_change_employees(p.roles):
            raise HTTPException(403, "onboarding needs hr-admin or it-admin")
        raise HTTPException(422, "body must be a JSON object")
    try:
        return onboard(request.app.state.repo, p, data)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from None
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/employees/{employee_id}/offboard")
def offboard_employee(request: Request, employee_id: int) -> dict:
    p = bearer_principal(request)
    try:
        return offboard(request.app.state.repo, p, employee_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from None
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/employees/{employee_id}/retry")
def retry_employee_onboarding(request: Request, employee_id: int) -> dict:
    p = bearer_principal(request)
    try:
        return retry_onboarding(request.app.state.repo, p, employee_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from None
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from None


@router.get("/audit")
def audit(request: Request, limit: int = Query(200, ge=1, le=1000)) -> list[dict]:
    p = bearer_principal(request)
    if not rights.can_read_audit(p.roles):
        raise HTTPException(403, "the audit log needs it-admin")
    return request.app.state.repo.list_audit(limit)
