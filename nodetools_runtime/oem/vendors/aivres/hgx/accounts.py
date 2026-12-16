"""Aivres HGX out-of-band account operations from nodeuser.avr."""
import re
import time
from nodetools_runtime.errors import CapUnsupported, NodetoolsError, TransportError
from nodetools_runtime.subjects import bmc_user_agent, firmware
from nodetools_runtime.transport.ipmi import Ipmi

BASE = "/redfish/v1/AccountService/Accounts"


def verify(device, name, password, deadline=None):
    if not isinstance(password, str) or not password:
        raise NodetoolsError("account check requires a password")
    options = getattr(device, "options", None)
    client = Ipmi(device.address, name, password,
                  timeout=getattr(options, "timeout", 10) or 10)
    budget = getattr(options, "node_timeout", None)
    started = getattr(device, "deadline_start", None)
    if deadline is None and budget:
        deadline = (started if started is not None else time.monotonic()) + budget
    client.set_deadline(deadline)
    client.debug_label = device.name if getattr(options, "debug", False) else None
    client.run("user", "list", "1")


def account(adapter, device, operation, name=None, value=None):
    if (device.role!="compute" or device.vars.get("platform")!="hgx"
            or device.vars.get("oem") not in ("aivres","kaytus")):
        raise CapUnsupported("Aivres account operations require an HGX compute node")
    if operation=="list":
        records=list(firmware.collection(device,BASE,required=True))
        return [adapter._label(device,"id={} user={} enabled={} role={} types={}".format(
            row.get("Id",path.rsplit("/",1)[-1]),row.get("UserName") or "NA",
            row.get("Enabled"),row.get("RoleId") or "NA",",".join(row.get("AccountTypes") or [])))
            for path,row in records if not name or row.get("UserName")==name] or [
                adapter._label(device,"No matching accounts")]
    if operation not in ("add","delete","check"):
        raise CapUnsupported("Aivres account operation unavailable")
    if not name or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,15}",name):
        raise NodetoolsError("provide a valid IPMI account name")
    if operation=="check":
        verify(device,name,value)
        return [adapter._label(device,"Account verified: "+name)]
    if name.casefold() in ("root","admin") or name in (
            device.cred("bmc_username"),device.cred("ipmi_bmc_username")):
        raise NodetoolsError("reserved and current administrator accounts are protected")
    client=device.ipmi
    if client is None:
        raise CapUnsupported("IPMI required for Aivres account changes")
    try:
        before=bmc_user_agent.users(client.run("user","list","1"))
    except ValueError as exc:
        raise TransportError(str(exc)) from None
    named=[ident for ident,row in before.items() if row["name"]==name]
    if len(named)>1:
        raise TransportError("duplicate IPMI username")
    empty=[ident for ident,row in before.items() if ident>=2 and not row["name"]]
    ident=named[0] if named else 8 if 8 in empty else next(iter(empty),None)
    if operation=="delete" and not named:
        return [adapter._label(device,"Account absent: "+name)]
    if ident is None or ident<2:
        raise NodetoolsError("no available nonreserved IPMI account slot")
    ident=str(ident)
    if operation=="add":
        if (not isinstance(value,str) or not 1<=len(value.encode())<=20
                or any(ord(c)<32 or ord(c)==127 for c in value)):
            raise NodetoolsError("IPMI password must contain 1-20 bytes without control characters")
        commands=[
            ("user","set","name",ident,name),
            ("user","set","password",ident,value),
            ("user","enable",ident),
            ("channel","setaccess","1",ident,"callin=on","ipmi=on","link=on","privilege=4"),
            ("sol","payload","enable","1",ident),
            ("sol","set","enabled","true","1"),
        ]
    else:
        commands=[
            ("user","disable",ident),
            ("channel","setaccess","1",ident,"callin=off","ipmi=off","link=off","privilege=15"),
            ("user","set","name",ident,""),
        ]
    completed=0
    try:
        for command in commands:
            client.run(*command)
            completed+=1
        after=bmc_user_agent.users(client.run("user","list","1"))
    except (NodetoolsError,ValueError):
        raise TransportError(f"Aivres account operation incomplete; {completed} steps completed; inspect before retry") from None
    row=after.get(int(ident),{})
    if operation=="add":
        valid=(row.get("name")==name and all(row.get(key) for key in ("callin","link","ipmi"))
               and row.get("privilege")=="ADMINISTRATOR")
    else:
        valid=not row.get("name") and not row.get("link") and not row.get("ipmi")
    if not valid:
        raise TransportError("Aivres account readback mismatch; inspect before retry")
    return [adapter._label(device,"Account "+("configured" if operation=="add" else "absent")+": "+name)]
