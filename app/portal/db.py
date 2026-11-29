"""Data access for the hr database, as role hr_app (SELECT/INSERT/UPDATE, never DELETE).

One short connection per request: the traffic is small, and a fresh connection survives the
database being stopped and started between working sessions without any pool to repair.
"""
import os

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

EMPLOYEE_COLUMNS = "id, name, email, department, status, role, created_at, updated_at"
# Offboarding only makes sense for someone who has (or failed to get) an account.
OFFBOARDABLE = ("active", "failed")


class DatabaseUnavailable(Exception):
    """No database configured (hr-test) or the database does not answer."""


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


class Repository:
    def _connect(self) -> psycopg.Connection:
        if not os.environ.get("PGHOST"):
            raise DatabaseUnavailable("no database configured")
        try:
            # sslmode comes from PGSSLMODE=require; libpq reads the other PG* variables itself.
            return psycopg.connect(row_factory=dict_row, connect_timeout=5)
        except psycopg.OperationalError as exc:
            raise DatabaseUnavailable(str(exc)) from exc

    def get_employee_by_email(self, email: str) -> dict | None:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT {EMPLOYEE_COLUMNS} FROM employees WHERE lower(email) = lower(%s)", (email,)
            ).fetchone()

    def get_employee(self, employee_id: int) -> dict | None:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT {EMPLOYEE_COLUMNS} FROM employees WHERE id = %s", (employee_id,)
            ).fetchone()

    def list_employees(self) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(f"SELECT {EMPLOYEE_COLUMNS} FROM employees ORDER BY id").fetchall()

    def create_employee(self, name: str, email: str, department: str, role: str, actor: str) -> dict:
        """Writes the employee (status onboarding) and the audit row in one transaction; the
        lifecycle poller picks the row up and does the rest."""
        with self._connect() as conn:
            try:
                # updated_at is set explicitly (not left to the column default), as for every
                # status write: the lifecycle poller names its workflow runs after it.
                row = conn.execute(
                    "INSERT INTO employees (name, email, department, role, status, updated_at)"
                    f" VALUES (%s, %s, %s, %s, 'onboarding', now()) RETURNING {EMPLOYEE_COLUMNS}",
                    (name, email, department, role),
                ).fetchone()
            except psycopg.errors.UniqueViolation as exc:
                raise Conflict("an employee with this e-mail address exists") from exc
            # No name or e-mail in the detail: the employee row already holds them (minimisation).
            self._audit(conn, actor, "onboard.requested", row["id"], {"role": role, "department": department})
            return row

    def request_offboard(self, employee_id: int, actor: str) -> dict:
        return self._change_status(employee_id, OFFBOARDABLE, "offboarding", "offboard.requested", actor)

    def request_retry(self, employee_id: int, actor: str) -> dict:
        """A failed run goes back to the poller, which starts a new run of the workflow that failed.
        Both workflows write status 'failed', so the last failure in the audit log decides: a failed
        offboarding must never come back as an onboarding, which would give a leaver access again.
        The row is locked first, so a failure that commits meanwhile is seen before the decision."""
        with self._connect() as conn:
            current = conn.execute(
                "SELECT status FROM employees WHERE id = %s FOR UPDATE", (employee_id,)
            ).fetchone()
            if current is None:
                raise NotFound("no such employee")
            if current["status"] != "failed":
                raise Conflict(f"status is {current['status']}")
            last = conn.execute(
                "SELECT action FROM audit_log WHERE employee_id = %s"
                " AND action IN ('onboard.failed', 'offboard.failed') ORDER BY id DESC LIMIT 1",
                (employee_id,),
            ).fetchone()
            if last is None:
                raise Conflict("no failed workflow on record to retry")
            new_status, action = (("offboarding", "offboard.requested") if last["action"] == "offboard.failed"
                                  else ("onboarding", "onboard.requested"))
            row = conn.execute(
                "UPDATE employees SET status = %s, updated_at = now()"
                f" WHERE id = %s RETURNING {EMPLOYEE_COLUMNS}",
                (new_status, employee_id),
            ).fetchone()
            self._audit(conn, actor, action, employee_id, {"previous_status": "failed"})
            return row

    def _change_status(self, employee_id: int, allowed_from: tuple, new_status: str, action: str, actor: str) -> dict:
        with self._connect() as conn:
            current = conn.execute(
                "SELECT status FROM employees WHERE id = %s FOR UPDATE", (employee_id,)
            ).fetchone()
            if current is None:
                raise NotFound("no such employee")
            if current["status"] not in allowed_from:
                raise Conflict(f"status is {current['status']}")
            # A new updated_at on every status write: the lifecycle poller puts it in the Step
            # Functions execution name, so a retry gets a fresh name instead of a refused one.
            row = conn.execute(
                "UPDATE employees SET status = %s, updated_at = now()"
                f" WHERE id = %s RETURNING {EMPLOYEE_COLUMNS}",
                (new_status, employee_id),
            ).fetchone()
            self._audit(conn, actor, action, employee_id, {"previous_status": current["status"]})
            return row

    def list_audit(self, limit: int = 200) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                "SELECT id, at, actor, action, employee_id, detail FROM audit_log ORDER BY id DESC LIMIT %s",
                (limit,),
            ).fetchall()

    @staticmethod
    def _audit(conn: psycopg.Connection, actor: str, action: str, employee_id: int, detail: dict) -> None:
        conn.execute(
            "INSERT INTO audit_log (actor, action, employee_id, detail) VALUES (%s, %s, %s, %s)",
            (actor, action, employee_id, Jsonb(detail)),
        )
