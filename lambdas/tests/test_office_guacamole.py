import json

import pytest

from conftest import ANNA, FakeConn, FakeHttp, fake_client
from lifecycle import common, guacamole, office

MI = "mi-0123456789abcdef0"


@pytest.fixture
def ssm(aws):
    sent = []
    client = fake_client(
        get_parameter=lambda Name: {"Parameter": {"Value": "mi-mgmt" if "mgmt01" in Name else "mi-fw"}},
        send_command=lambda **k: sent.append(k) or {"Command": {"CommandId": f"c{len(sent)}"}},
    )
    client.sent = sent
    aws["ssm"] = client
    return client


def test_workstation_create_sends_one_validated_command(ssm):
    out = office.handler({"action": "workstation_create", "employee_id": 42, "role": "developer"})
    assert out == {"command_id": "c1", "instance_id": "mi-mgmt"}
    cmd = ssm.sent[0]
    assert cmd["InstanceIds"] == ["mi-mgmt"] and cmd["DocumentName"] == "AWS-RunShellScript"
    assert cmd["Parameters"]["commands"] == ["sudo /opt/innovatech/workstation.sh create 42 developer"]
    assert cmd["Parameters"]["executionTimeout"] == ["3600"]


@pytest.mark.parametrize("event", [
    {"action": "workstation_create", "employee_id": 42, "role": "hr; rm -rf /"},
    {"action": "workstation_create", "employee_id": "42; reboot", "role": "hr"},
    {"action": "quarantine_release", "ip": "8.8.8.8"},
    {"action": "quarantine_release", "ip": "10.10.10.5 && reboot"},
    {"action": "reboot"},
])
def test_bad_input_never_reaches_a_shell(ssm, event):
    with pytest.raises((common.WorkflowError, ValueError)):
        office.handler(event)
    assert ssm.sent == []


def test_quarantine_release_targets_fw01(ssm):
    office.handler({"action": "quarantine_release", "ip": "10.10.10.21"})
    assert ssm.sent[0]["InstanceIds"] == ["mi-fw"]
    assert ssm.sent[0]["Parameters"]["commands"] == ["sudo /opt/innovatech/quarantine.sh release 10.10.10.21"]


def test_quarantine_block_skips_without_workstation(ssm, aws):
    sm = fake_client()

    def missing(SecretId):
        raise sm.exceptions.ResourceNotFoundException()

    sm.get_secret_value = missing
    aws["secretsmanager"] = sm
    assert office.handler({"action": "quarantine_block", "employee_id": 42}) == {"skipped": True}
    assert ssm.sent == []


def test_quarantine_block_uses_workstation_address(ssm, aws):
    aws["secretsmanager"] = fake_client(get_secret_value=lambda SecretId: {
        "SecretString": json.dumps({"username": "u", "password": "p", "ip": "10.10.10.21"})})
    out = office.handler({"action": "quarantine_block", "employee_id": 42})
    assert out["skipped"] is False
    assert ssm.sent[0]["Parameters"]["commands"] == ["sudo /opt/innovatech/quarantine.sh block 10.10.10.21"]


@pytest.mark.parametrize("status", ["Pending", "InProgress", "Delayed"])
def test_poll_running(aws, status):
    aws["ssm"] = fake_client(get_command_invocation=lambda **k: {"Status": status})
    assert office.handler({"action": "poll", "command_id": "c1", "instance_id": "mi-mgmt"}) == {"done": False, "result": {}}


def test_poll_success_parses_last_line(aws):
    out = "cloning...\nregistered\n" + json.dumps({"vm": "ws-42", "ip": "10.10.10.21", "managed_instance_id": MI}) + "\n"
    aws["ssm"] = fake_client(get_command_invocation=lambda **k: {"Status": "Success", "StandardOutputContent": out})
    res = office.handler({"action": "poll", "command_id": "c1", "instance_id": "mi-mgmt"})
    assert res == {"done": True, "result": {"vm": "ws-42", "ip": "10.10.10.21", "managed_instance_id": MI}}


def test_poll_failure_raises_without_output(aws):
    aws["ssm"] = fake_client(get_command_invocation=lambda **k: {"Status": "Failed", "StandardOutputContent": "secret"})
    with pytest.raises(common.WorkflowError) as e:
        office.handler({"action": "poll", "command_id": "c1", "instance_id": "mi-mgmt"})
    assert "secret" not in str(e.value)


def test_poll_before_invocation_exists(aws):
    client = fake_client()

    def missing(**_):
        raise client.exceptions.InvocationDoesNotExist()

    client.get_command_invocation = missing
    aws["ssm"] = client
    assert office.handler({"action": "poll", "command_id": "c1", "instance_id": "mi-mgmt"}) == {"done": False, "result": {}}


ROLE_ASSOC = "innovatech-cs3-ansible-ws-hr"


@pytest.mark.parametrize("assocs,done", [
    ([], False),
    ([(ROLE_ASSOC, "Success"), ("other", "Pending")], False),
    ([(ROLE_ASSOC, "Success"), ("other", "Failed")], False),
    ([(ROLE_ASSOC, "Success"), ("other", "Success")], True),
    # Another role's or an unrelated association alone must not release the VM.
    ([("innovatech-cs3-ansible-ws-developer", "Success")], False),
    # A Windows desktop passes with the PowerShell baseline of its role, not with another role's.
    ([("innovatech-cs3-windows-ws-hr", "Success")], True),
    ([("innovatech-cs3-windows-ws-hr", "Failed")], False),
    ([("innovatech-cs3-windows-ws-finance", "Success")], False),
])
def test_baseline(aws, assocs, done):
    aws["ssm"] = fake_client(describe_instance_associations_status=lambda InstanceId: {
        "InstanceAssociationStatusInfos": [{"AssociationName": n, "Status": s} for n, s in assocs]})
    res = office.handler({"action": "baseline", "managed_instance_id": MI, "role": "hr", "attempt": 3})
    assert res["done"] is done and res["attempt"] == 4


@pytest.mark.parametrize("pages,done", [
    # The role's association passes on page one, another one fails on page two.
    ([[(ROLE_ASSOC, "Success")], [("other", "Failed")]], False),
    # The role's association is only on page two.
    ([[("other", "Success")], [(ROLE_ASSOC, "Success")]], True),
])
def test_baseline_reads_every_page(aws, pages, done):
    def describe(InstanceId, NextToken=None):
        i = int(NextToken or 0)
        page = {"InstanceAssociationStatusInfos": [{"AssociationName": n, "Status": s} for n, s in pages[i]]}
        if i + 1 < len(pages):
            page["NextToken"] = str(i + 1)
        return page
    aws["ssm"] = fake_client(describe_instance_associations_status=describe)
    assert office.handler({"action": "baseline", "managed_instance_id": MI, "role": "hr", "attempt": 0})["done"] is done


def test_baseline_needs_role(aws):
    with pytest.raises(common.WorkflowError):
        office.handler({"action": "baseline", "managed_instance_id": MI, "attempt": 0})


def test_baseline_times_out(aws):
    aws["ssm"] = fake_client()
    with pytest.raises(common.WorkflowError):
        office.handler({"action": "baseline", "managed_instance_id": MI, "role": "hr", "attempt": 45, "max_attempts": 45})


GUAC = "/desktop/api"
DS = f"{GUAC}/session/data/postgresql"
LOGIN = {"tokens": (200, {"authToken": "t", "dataSource": "postgresql", "availableDataSources": ["openid", "postgresql"]})}


@pytest.fixture
def emp_db(monkeypatch, secrets):
    conn = FakeConn([ANNA])
    monkeypatch.setattr(common, "db", lambda: conn)
    secrets["innovatech-cs3/workstation/ws-42"] = {"username": "anna", "password": "pw", "ip": "10.10.10.21"}
    return conn


def test_guacamole_create_user_connection_and_permission(monkeypatch, emp_db):
    http = FakeHttp({("POST", f"{GUAC}/tokens"): LOGIN["tokens"],
                     ("GET", f"{DS}/users/"): (404, None),
                     ("POST", f"{DS}/users"): (200, {}),
                     ("GET", f"{DS}/connections"): (200, {"1": {"name": "ws-7"}}),
                     ("POST", f"{DS}/connections"): (200, {"identifier": "9"}),
                     ("PATCH", f"{DS}/users/"): (204, None)})
    monkeypatch.setattr(common, "http", http)
    assert guacamole.handler({"action": "create", "employee_id": 42}) == {"connection": "ws-42"}
    assert http.called("POST", f"{DS}/users")[0][2]["username"] == "anna.devries@innovatech.test"
    conn = http.called("POST", f"{DS}/connections")[0][2]
    assert conn["name"] == "ws-42" and conn["protocol"] == "rdp" and conn["parameters"]["hostname"] == "10.10.10.21"
    patch = http.called("PATCH", f"{DS}/users/anna.devries%40innovatech.test/permissions")[0][2]
    assert patch == [{"op": "add", "path": "/connectionPermissions/9", "value": "READ"}]


def test_guacamole_rejects_address_outside_office(monkeypatch, emp_db, secrets):
    secrets["innovatech-cs3/workstation/ws-42"]["ip"] = "10.50.10.10"
    monkeypatch.setattr(common, "http", FakeHttp({("POST", f"{GUAC}/tokens"): LOGIN["tokens"]}))
    with pytest.raises(common.WorkflowError):
        guacamole.handler({"action": "create", "employee_id": 42})


def test_guacamole_delete_ends_sessions_then_removes(monkeypatch, emp_db):
    http = FakeHttp({("POST", f"{GUAC}/tokens"): LOGIN["tokens"],
                     ("GET", f"{DS}/activeConnections"): (200, {"a1": {"username": "anna.devries@innovatech.test"},
                                                                 "a2": {"username": "someone@innovatech.test"}}),
                     ("PATCH", f"{DS}/activeConnections"): (204, None),
                     ("GET", f"{DS}/connections"): (200, {"9": {"name": "ws-42"}}),
                     ("DELETE", f"{DS}/connections/9"): (204, None),
                     ("DELETE", f"{DS}/users/"): (204, None)})
    monkeypatch.setattr(common, "http", http)
    out = guacamole.handler({"action": "delete", "employee_id": 42})
    assert out == {"connection": "ws-42", "sessions_ended": 1}
    assert http.called("PATCH", f"{DS}/activeConnections")[0][2] == [{"op": "remove", "path": "/a1"}]
    assert http.called("DELETE", f"{DS}/connections/9")


def test_guacamole_user_name_is_lower_case_email(monkeypatch, emp_db):
    emp_db.employees[42]["email"] = "Anna.DeVries@Innovatech.test"
    http = FakeHttp({("POST", f"{GUAC}/tokens"): LOGIN["tokens"],
                     ("GET", f"{DS}/activeConnections"): (200, {"a1": {"username": "anna.devries@innovatech.test"}}),
                     ("PATCH", f"{DS}/activeConnections"): (204, None),
                     ("GET", f"{DS}/connections"): (200, {}),
                     ("DELETE", f"{DS}/users/anna.devries%40innovatech.test"): (204, None)})
    monkeypatch.setattr(common, "http", http)
    assert guacamole.handler({"action": "delete", "employee_id": 42})["sessions_ended"] == 1
