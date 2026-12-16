"""Supermicro HGX AccountService operations from nodeuser.smc."""
import re
import time
from nodetools_runtime.errors import CapUnsupported, NodetoolsError, TransportError
from nodetools_runtime.subjects import common, firmware
from nodetools_runtime.transport.redfish import Redfish

BASE = "/redfish/v1/AccountService/Accounts"


def records(device):
    rows = list(firmware.collection(device, BASE, required=True))
    for path, row in rows:
        if not re.fullmatch(re.escape(BASE) + r"/[A-Za-z0-9_-]+", path):
            raise TransportError("invalid Supermicro account resource")
    if len({path for path, row in rows}) != len(rows):
        raise TransportError("duplicate Supermicro account resource")
    return rows


def account(adapter, device, operation, name=None, value=None):
    if (device.role != "compute" or device.vars.get("platform") != "hgx"
            or device.vars.get("oem") != "smc"):
        raise CapUnsupported("Supermicro accounts require an HGX compute node")
    if operation == "check":
        if not name or value is None:
            raise NodetoolsError("account check requires name and password")
        connection = Redfish(device.address, name, value,
                             timeout=getattr(getattr(device, "options", None), "timeout", 10))
        options = getattr(device, "options", None)
        started = getattr(device, "deadline_start", None)
        budget = getattr(options, "node_timeout", None)
        if budget:
            connection.set_deadline((started if started is not None else time.monotonic()) + budget)
        connection.debug_label = device.name if getattr(options, "debug", False) else None
        try:
            status, body = connection.get_raw(BASE)
            if status != 200 or not isinstance(body, dict) or not isinstance(body.get("Members"), list):
                raise TransportError("Supermicro account verification failed")
        finally:
            connection.close()
        return [adapter._label(device, "Account verified: " + name)]
    if operation not in ("list", "add", "delete"):
        raise CapUnsupported("Supermicro account operation unavailable")
    if operation != "list":
        if not name or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,15}", name):
            raise NodetoolsError("provide a valid account name")
        if name.casefold() in ("root", "admin") or name == device.cred("bmc_username"):
            raise NodetoolsError("reserved and current administrator accounts are protected")
    rows = records(device)
    selected = [(path, row) for path, row in rows if row.get("UserName") == name]
    if len(selected) > 1:
        raise TransportError("duplicate Supermicro account name")
    if operation == "list":
        return [adapter._label(device, "id={} user={} enabled={} role={}".format(
            row.get("Id", path.rsplit("/",1)[-1]), row.get("UserName") or "NA",
            row.get("Enabled"), row.get("RoleId") or "NA"))
            for path, row in rows if not name or row.get("UserName") == name] or [
                adapter._label(device, "No matching accounts")]
    if operation == "add":
        if selected:
            raise NodetoolsError("account already exists; use account check to verify credentials")
        if not isinstance(value, str) or not value or any(ord(c)<32 or ord(c)==127 for c in value):
            raise NodetoolsError("provide a password without control characters")
        body = {"UserName":name, "Password":value, "RoleId":"Administrator",
                "Enabled":True, "AccountTypes":["Redfish","IPMI"]}
        common.require_write_success(BASE, device.redfish.post(BASE, body))
        selected = [(path,row) for path,row in records(device) if row.get("UserName")==name]
        if (len(selected)!=1 or selected[0][1].get("Enabled") is not True
                or selected[0][1].get("RoleId")!="Administrator"
                or not {"Redfish","IPMI"}.issubset(selected[0][1].get("AccountTypes") or [])):
            raise TransportError("Supermicro account creation not confirmed; inspect before retry")
        return [adapter._label(device,"Account created and verified: "+name)]
    if selected:
        path = selected[0][0]
        common.require_write_success(path, device.redfish.delete(path))
        if any(row.get("UserName")==name for _,row in records(device)):
            raise TransportError("Supermicro account deletion not confirmed; inspect before retry")
    return [adapter._label(device,"Account absent: "+name)]
