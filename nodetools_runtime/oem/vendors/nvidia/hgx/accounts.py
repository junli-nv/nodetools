"""DGX HGX out-of-band Operator accounts and password changes."""
import re
import time

from nodetools_runtime.errors import CapUnsupported, NodetoolsError, TransportError
from nodetools_runtime.subjects import common, firmware
from nodetools_runtime.transport.redfish import Redfish

BASE = "/redfish/v1/AccountService/Accounts"


def records(device):
    rows = list(firmware.collection(device, BASE, required=True))
    if any(not re.fullmatch(re.escape(BASE) + r"/[A-Za-z0-9_-]+", path)
           for path, row in rows):
        raise TransportError("invalid DGX account resource")
    if len({path for path, row in rows}) != len(rows):
        raise TransportError("duplicate DGX account resource")
    return rows


def verify(device, name, password):
    selected = [(path, row) for path, row in records(device) if row.get("UserName") == name]
    if len(selected) != 1:
        raise NodetoolsError("account not found or ambiguous")
    path = selected[0][0]
    options = getattr(device, "options", None)
    client = Redfish(device.address, name, password,
                     timeout=getattr(options, "timeout", 10) or 10)
    budget = getattr(options, "node_timeout", None)
    started = getattr(device, "deadline_start", None)
    if budget:
        client.set_deadline((started if started is not None else time.monotonic()) + budget)
    client.debug_label = device.name if getattr(options, "debug", False) else None
    try:
        status, body = client.get_raw(path)
        if status != 200 or not isinstance(body, dict) or body.get("UserName") != name:
            raise TransportError("DGX account verification failed")
    finally:
        client.close()


def account(adapter, device, operation, name=None, value=None):
    if (device.role != "compute" or device.vars.get("platform") != "hgx"
            or device.vars.get("oem") not in ("dgx", "nvidia")):
        raise CapUnsupported("DGX accounts require an HGX compute node")
    if operation not in ("list", "add", "password", "check"):
        raise CapUnsupported("DGX accounts provide list/add/password/check")
    if operation != "list":
        if not name or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,15}", name):
            raise NodetoolsError("provide a valid account name")
        if not isinstance(value, str) or not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise NodetoolsError("provide a password without control characters")
    if operation == "check":
        verify(device, name, value)
        return [adapter._label(device, "Account verified: " + name)]
    rows = records(device)
    selected = [(path, row) for path, row in rows if row.get("UserName") == name]
    if len(selected) > 1:
        raise TransportError("duplicate DGX account name")
    if operation == "list":
        return [adapter._label(device, "id={} user={} enabled={} role={}".format(
            row.get("Id", path.rsplit("/", 1)[-1]), row.get("UserName") or "NA",
            row.get("Enabled"), row.get("RoleId") or "NA"))
            for path, row in rows if not name or row.get("UserName") == name] or [
                adapter._label(device, "No matching accounts")]
    if operation == "add":
        if selected:
            raise NodetoolsError("account already exists; use account check or password")
        common.require_write_success(BASE, device.redfish.post(
            BASE, {"UserName": name, "Password": value, "RoleId": "Operator"}))
        selected = [(path, row) for path, row in records(device) if row.get("UserName") == name]
        if len(selected) != 1 or selected[0][1].get("RoleId") != "Operator":
            raise TransportError("DGX account creation not confirmed; inspect before retry")
    else:
        if len(selected) != 1:
            raise NodetoolsError("account not found")
        path = selected[0][0]
        common.require_write_success(path, device.redfish.patch(path, {"Password": value}))
    verify(device, name, value)
    return [adapter._label(device, "Account configured and verified: " + name)]
