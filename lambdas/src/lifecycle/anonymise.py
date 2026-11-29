"""GDPR storage limitation (FR-13): anonymises offboarded employees after the retention period.

Runs on a daily schedule and once at every deploy. For each offboarded row older than
RETENTION_DAYS (default 30) that still holds a real name: delete the disabled Keycloak user
(it also stores the name and e-mail), then replace name and e-mail in the row and add an audit row.
The id, department, role and the audit trail stay, so statistics and the history remain usable.
A row whose Keycloak call fails stays as it is and is tried again on the next run.
"""
import os

from . import common, keycloak

MARK = "anonymised-"


def handler(_event=None, _context=None):
    days = int(os.environ.get("RETENTION_DAYS", "30"))
    conn = common.db()
    try:
        rows = conn.run(
            "SELECT id, email FROM employees WHERE status = 'offboarded' "
            "AND updated_at < now() - make_interval(days => :d) AND email NOT LIKE :m ORDER BY id",
            # The full marker form: a real address may start with "anonymised-", none ends in .invalid.
            d=days, m=MARK + "%@invalid",
        )
        if not rows:
            return {"anonymised": 0}
        kc = keycloak.Keycloak()
        done = []
        for employee_id, email in rows:
            try:
                removed = keycloak.delete(kc, email)
            except (common.TransientError, common.WorkflowError) as e:
                common.log.warning("employee %s: Keycloak user not removed (%s); next run tries again", employee_id, e)
                continue
            conn.run("START TRANSACTION")
            conn.run(
                "UPDATE employees SET name = 'Anonymised', email = :e, updated_at = now() WHERE id = :id",
                e=f"{MARK}{employee_id}@invalid", id=employee_id,
            )
            common.audit(conn, "employee.anonymised", employee_id,
                         {"retention_days": days, "keycloak_user_removed": removed})
            conn.run("COMMIT")
            done.append(employee_id)
        common.log.info("anonymised %d of %d rows", len(done), len(rows))
        return {"anonymised": len(done), "ids": done}
    finally:
        conn.close()
