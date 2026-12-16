"""Dell HGX account role workflow from nodeuser.dell."""
import re
from nodetools_runtime.errors import CapUnsupported, NodetoolsError, TransportError


def account(adapter,device,operation,name=None,value=None):
    if (device.role!="compute" or device.vars.get("platform")!="hgx"
            or device.vars.get("oem")!="dell"):
        raise CapUnsupported("Dell account roles require an HGX compute node")
    if operation not in ("list","role"):
        raise CapUnsupported("Dell legacy account migration provides list/role; use nodeos bmc for provisioning")
    ident=name or "9"
    if not re.fullmatch(r"(?:[2-9]|1[0-6])",ident):
        raise NodetoolsError("provide a nonreserved Dell account ID from 2 to 16")
    key=f"iDRAC.Users.{ident}.Role"
    current=adapter._racadm(device,"get",key)
    if value is not None:
        if operation!="role" or value!="Administrator":
            raise NodetoolsError("Dell role update requires Administrator")
        if not re.search(r"(?m)^Role=Administrator\s*$",current):
            adapter._racadm(device,"set",key,"Administrator")
            current=adapter._racadm(device,"get",key)
            if not re.search(r"(?m)^Role=Administrator\s*$",current):
                raise TransportError("Dell account role readback mismatch; inspect before retry")
    lines=[line.strip() for line in current.splitlines() if line.strip()]
    if not lines:
        raise TransportError("Dell returned no account role")
    return [adapter._label(device,f"account={ident} "+line) for line in lines]
