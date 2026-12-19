"""Lenovo HGX OneCLI account provisioning from nodeipmi.lenovo."""
import re
import shutil
import subprocess
import tempfile
import time

from nodetools_runtime.core.diagnostics import debug
from nodetools_runtime.errors import CapUnsupported, NodetoolsError, TransportError
from nodetools_runtime.transport.ipmi import Ipmi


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
            or device.vars.get("oem")!="lenovo"):
        raise CapUnsupported("Lenovo account operations require an HGX compute node")
    if operation not in ("list","add","check"):
        raise CapUnsupported("Lenovo legacy account workflow provides list/add/check")
    if operation!="list" and (not name or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,15}",name)):
        raise NodetoolsError("provide a valid account name")
    if operation=="check":
        verify(device,name,value)
        return [adapter._label(device,"Account verified: "+name)]
    if operation=="add":
        if name.casefold() in ("root","admin") or name==device.cred("bmc_username"):
            raise NodetoolsError("reserved and current administrator accounts are protected")
        if not isinstance(value,str) or not value or any(ord(c)<32 or ord(c)==127 for c in value):
            raise NodetoolsError("provide a password without control characters")
    tool=shutil.which("onecli") or shutil.which("/opt/lenovo/onecli/onecli")
    if not tool:
        raise NodetoolsError("OneCLI not found; use the Lenovo HGX installer")
    options=getattr(device,"options",None)
    seconds=getattr(options,"node_timeout",None) or 120
    started=getattr(device,"deadline_start",None)
    deadline=(started if started is not None else time.monotonic())+seconds
    user=device.cred("bmc_username")
    override=getattr(options,"password",None)
    password=override if override is not None else device.cred("bmc_password")
    if not user or not password or not device.address:
        raise NodetoolsError("OneCLI requires BMC address and credentials")
    credentials=f"{user}:{password}@{device.address}"
    completed=[]

    def run(action,*arguments):
        request_timeout=(getattr(options,"timeout",60)
                         if getattr(options,"timeout_explicit",False) else 60)
        remaining=min(request_timeout,deadline-time.monotonic())
        if remaining<=0:
            raise TransportError("OneCLI account budget exhausted; inspect before retry")
        debug(getattr(options,"debug",False),"onecli:"+device.name,"bmcuser "+action)
        with tempfile.TemporaryDirectory(prefix="nodetools-onecli-") as work:
            try:
                result=subprocess.run([tool,"misc","bmcuser",action,"-b",credentials,*arguments],
                                      cwd=work,capture_output=True,text=True,timeout=remaining,
                                      stdin=subprocess.DEVNULL)
            except (OSError,subprocess.TimeoutExpired) as exc:
                raise TransportError("OneCLI "+type(exc).__name__+"; inspect before retry") from None
        debug(getattr(options,"debug",False),"onecli:"+device.name,
              "bmcuser {} exit={}".format(action,result.returncode))
        if result.returncode:
            raise TransportError("OneCLI account operation failed; completed="+",".join(completed))
        return result.stdout

    def find(table):
        matches=[]
        for line in table.splitlines():
            columns=[cell.strip() for cell in line.strip().strip("|").split("|")] if "|" in line else line.split()
            if len(columns)>=2:
                if columns[0]==name and columns[1].isdigit():
                    matches.append(columns[1])
                elif columns[0].isdigit() and columns[1]==name:
                    matches.append(columns[0])
        if len(matches)>1:
            raise TransportError("duplicate OneCLI account name")
        return matches[0] if matches else None

    table=run("list")
    if operation=="list":
        lines=[line for line in table.splitlines() if line.strip() and "password" not in line.casefold()]
        return [adapter._label(device,line) for line in lines] or [
            adapter._label(device,"No accounts reported")]
    ident=find(table)
    if ident is None:
        run("create","--username",name,"--password",value,"--role","admin")
        completed.append("create")
        ident=find(run("list"))
        if ident is None:
            raise TransportError("OneCLI account creation not confirmed; inspect before retry")
    if int(ident)<2:
        raise NodetoolsError("reserved Lenovo account ID")
    run("set","--id",ident,"--username",name,"--password",value,
        "--status","enabled","--accounttypes","IPMI,Redfish,WebUI,ManagerConsole")
    completed.append("enable protocols")
    if find(run("list"))!=ident:
        raise TransportError("OneCLI account readback mismatch; inspect before retry")
    verify(device,name,value,deadline)
    return [adapter._label(device,"Account configured and verified: "+name)]
