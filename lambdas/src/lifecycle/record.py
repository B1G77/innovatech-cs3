"""Writes the employee status and an audit row (actor "workflow") for one workflow step.

Event: {"employee_id": 42, "action": "onboard.started", "status": "active" (optional),
        "expect_status": "onboarding" (optional), "detail": {...} (optional)}
Returns {"role": "<role>"}: the only employee field the next steps need. The role is not personal data,
so it may appear in the execution history; name and e-mail never do.
"""
from . import common

STATUSES = ("onboarding", "active", "failed", "offboarding", "offboarded")


def handler(event, _context=None):
    employee_id = int(event["employee_id"])
    status = event.get("status")
    if status is not None and status not in STATUSES:
        raise common.WorkflowError(f"unknown status {status}")
    conn = common.db()
    try:
        row = common.employee(conn, employee_id)
        expect = event.get("expect_status")
        if expect and row["status"] != expect:
            # Someone changed the row after the poller saw it: stop instead of acting on stale intent.
            raise common.WorkflowError(f"employee {employee_id} has status {row['status']}, expected {expect}")
        # Status and audit row change together or not at all.
        conn.run("START TRANSACTION")
        if status is not None:
            conn.run("UPDATE employees SET status = :s, updated_at = now() WHERE id = :id", s=status, id=employee_id)
        common.audit(conn, event["action"], employee_id, event.get("detail"))
        conn.run("COMMIT")
        common.log.info("employee %s: %s", employee_id, event["action"])
        return {"role": row["role"]}
    finally:
        conn.close()
