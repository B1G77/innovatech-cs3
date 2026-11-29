import pytest

from conftest import ANNA, FakeConn, fake_client
from lifecycle import common, poller, record


def test_record_sets_status_and_audits_in_one_transaction(monkeypatch, secrets):
    conn = FakeConn([ANNA])
    monkeypatch.setattr(common, "db", lambda: conn)
    out = record.handler({"employee_id": 42, "status": "active", "action": "onboard.completed",
                          "detail": {"execution": "arn:x"}})
    assert out == {"role": "hr"}
    sqls = [s for s, _ in conn.statements]
    assert sqls.index("START TRANSACTION") < sqls.index("COMMIT")
    assert conn.employees[42]["status"] == "active"
    audit = conn.sql("INSERT INTO audit_log")[0]
    assert audit["a"] == "workflow" and audit["act"] == "onboard.completed" and audit["id"] == 42
    assert conn.closed


def test_record_refuses_a_row_that_changed(monkeypatch, secrets):
    conn = FakeConn([{**ANNA, "status": "active"}])
    monkeypatch.setattr(common, "db", lambda: conn)
    with pytest.raises(common.WorkflowError):
        record.handler({"employee_id": 42, "action": "onboard.started", "expect_status": "onboarding"})
    assert not conn.sql("INSERT INTO audit_log")


def test_record_rejects_unknown_status(monkeypatch):
    with pytest.raises(common.WorkflowError):
        record.handler({"employee_id": 42, "status": "deleted", "action": "x"})


def test_poller_starts_one_execution_per_row_with_stable_names(monkeypatch, aws, secrets):
    conn = FakeConn(rows={"SELECT id, status, CAST": [[42, "onboarding", 1764400000], [43, "offboarding", 1764400100]]})
    monkeypatch.setattr(common, "db", lambda: conn)
    monkeypatch.setenv("DRY_RUN_OFFICE", "true")
    started = []
    aws["stepfunctions"] = fake_client(start_execution=lambda **k: started.append(k))
    out = poller.handler()
    assert [s["name"] for s in started] == ["onboard-42-1764400000", "offboard-43-1764400100"]
    assert started[0]["stateMachineArn"].endswith(":innovatech-cs3-onboard")
    assert started[1]["stateMachineArn"].endswith(":innovatech-cs3-offboard")
    assert started[0]["input"] == '{"employee_id": 42, "dry_run_office": true}'
    assert out["already_finished"] == []


def test_poller_skips_finished_executions(monkeypatch, aws, secrets):
    conn = FakeConn(rows={"SELECT id, status, CAST": [[42, "onboarding", 1]]})
    monkeypatch.setattr(common, "db", lambda: conn)
    sfn = fake_client()

    def start(**_):
        raise sfn.exceptions.ExecutionAlreadyExists()

    sfn.start_execution = start
    aws["stepfunctions"] = sfn
    assert poller.handler() == {"started": [], "already_finished": ["onboard-42-1"]}


def test_poller_without_rows_starts_nothing(monkeypatch, aws, secrets):
    monkeypatch.setattr(common, "db", lambda: FakeConn())
    aws["stepfunctions"] = fake_client(start_execution=lambda **k: pytest.fail("no start expected"))
    assert poller.handler()["started"] == []
