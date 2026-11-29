"""Runs every minute: starts a workflow for each employee row with status onboarding or offboarding.

The portal holds no AWS credentials, so it only writes the row; this poller turns the row into a
Step Functions execution. The execution name is derived from the row (id + updated_at), so calling
StartExecution again for the same row while it runs is harmless: Step Functions treats a running
execution with the same name and input as the same execution, and refuses a name it already finished.
"""
import json
import os

import boto3

from . import common

KINDS = {"onboarding": "onboard", "offboarding": "offboard"}


def handler(_event=None, _context=None):
    dry_run = os.environ.get("DRY_RUN_OFFICE", "false").lower() == "true"
    arns = {"onboard": os.environ["ONBOARD_ARN"], "offboard": os.environ["OFFBOARD_ARN"]}
    conn = common.db()
    try:
        rows = conn.run(
            "SELECT id, status, CAST(EXTRACT(EPOCH FROM updated_at) AS BIGINT) FROM employees "
            "WHERE status IN ('onboarding', 'offboarding') ORDER BY id"
        )
    finally:
        conn.close()

    sfn = boto3.client("stepfunctions")
    started, already = [], []
    for employee_id, status, epoch in rows:
        kind = KINDS[status]
        name = f"{kind}-{employee_id}-{epoch}"
        payload = json.dumps({"employee_id": employee_id, "dry_run_office": dry_run})
        try:
            sfn.start_execution(stateMachineArn=arns[kind], name=name, input=payload)
            started.append(name)
        except sfn.exceptions.ExecutionAlreadyExists:
            # A finished execution with this name: the workflow ran and could not change the status
            # (for example the database was down at its last step). A human re-tries from the portal.
            already.append(name)
    if already:
        common.log.warning("executions already finished for: %s", ", ".join(already))
    common.log.info("rows %d, started or running %d", len(rows), len(started))
    return {"started": started, "already_finished": already}
