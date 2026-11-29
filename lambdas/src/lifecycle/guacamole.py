"""Desktop access in Guacamole: one RDP connection ws-<id>, granted to that employee only.

Event: {"action": "create" | "delete", "employee_id": 42}
- create: Guacamole user (name = e-mail, the OpenID login name) and connection ws-<id> with the
  workstation login from Secrets Manager; READ permission for that user only. Safe to run twice.
- delete: ends the user's active sessions, deletes the connection and the user. Missing items count as done.
"""
import os
import secrets as pysecrets
import urllib.parse

from . import common
from .office import _ip


class Guacamole:
    def __init__(self):
        self.base = os.environ["GUACAMOLE_URL"].rstrip("/") + "/api"
        admin = common.secret(os.environ["GUACAMOLE_SECRET"])
        _, tok = common.http("POST", f"{self.base}/tokens", ok=(200,),
                             form={"username": admin["username"], "password": admin["password"]})
        self.headers = {"Guacamole-Token": tok["authToken"]}
        # The database (JDBC) data source stores users and connections; OpenID only logs people in.
        sources = tok.get("availableDataSources") or [tok["dataSource"]]
        self.ds = "postgresql" if "postgresql" in sources else tok["dataSource"]

    def call(self, method, path, body=None, ok=(200, 204)):
        return common.http(method, f"{self.base}/session/data/{self.ds}{path}", body=body,
                           headers=self.headers, ok=ok)

    def connection_id(self, name):
        _, conns = self.call("GET", "/connections")
        for ident, conn in (conns or {}).items():
            if conn.get("name") == name:
                return ident
        return None


def login_name(emp):
    """Keycloak sends the e-mail claim in lower case; Guacamole matches user names exactly."""
    return emp["email"].lower()


def create(g, emp, login):
    user = urllib.parse.quote(login_name(emp), safe="")
    status, _ = g.call("GET", f"/users/{user}", ok=(200, 404))
    if status == 404:
        # Random password that nobody keeps: people log in through Keycloak (OpenID), never with it.
        g.call("POST", "/users", body={"username": login_name(emp), "password": pysecrets.token_urlsafe(32),
                                       "attributes": {}})
    name = f"ws-{emp['id']}"
    ident = g.connection_id(name)
    if ident is None:
        _, conn = g.call("POST", "/connections", body={
            "parentIdentifier": "ROOT", "name": name, "protocol": "rdp",
            "parameters": {"hostname": login["ip"], "port": "3389", "username": login["username"],
                           "password": login["password"], "security": "any", "ignore-cert": "true"},
            "attributes": {"max-connections": "1", "max-connections-per-user": "1"},
        })
        ident = conn["identifier"]
    g.call("PATCH", f"/users/{user}/permissions",
           body=[{"op": "add", "path": f"/connectionPermissions/{ident}", "value": "READ"}])
    return {"connection": name}


def delete(g, emp):
    _, active = g.call("GET", "/activeConnections")
    mine = [key for key, a in (active or {}).items() if a.get("username") == login_name(emp)]
    if mine:
        g.call("PATCH", "/activeConnections", body=[{"op": "remove", "path": f"/{key}"} for key in mine])
    name = f"ws-{emp['id']}"
    ident = g.connection_id(name)
    if ident is not None:
        g.call("DELETE", f"/connections/{ident}", ok=(204, 404))
    g.call("DELETE", f"/users/{urllib.parse.quote(login_name(emp), safe='')}", ok=(204, 404))
    return {"connection": name, "sessions_ended": len(mine)}


def handler(event, _context=None):
    action = event["action"]
    if action not in ("create", "delete"):
        raise common.WorkflowError(f"unknown action {action}")
    conn = common.db()
    try:
        emp = common.employee(conn, event["employee_id"])
    finally:
        conn.close()
    g = Guacamole()
    if action == "delete":
        result = delete(g, emp)
    else:
        login = common.secret(f"innovatech-cs3/workstation/ws-{emp['id']}")
        login["ip"] = _ip(login["ip"])  # only an office workstation address becomes an RDP target
        result = create(g, emp, login)
    common.log.info("guacamole %s for employee %s", action, emp["id"])
    return result
