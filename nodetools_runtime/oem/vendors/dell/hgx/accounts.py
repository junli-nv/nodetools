"""Dell HGX account role workflow from nodeuser.dell."""
import re
from nodetools_runtime.errors import CapUnsupported, NodetoolsError, TransportError


def account(adapter,device,operation,name=None,value=None):
    if (device.role!="compute" or device.vars.get("platform")!="hgx"
            or device.vars.get("oem")!="dell"):
        raise CapUnsupported("Dell account roles require an HGX compute node")
    if operation not in ("list","role"):
        raise CapUnsupported("Dell legacy account migration provides list/role; use nodeos bmc for provisioning")
    if operation == "list":
        if value is not None or (name is not None and not re.fullmatch(r"(?:[1-9]|1[0-6])", name)):
            raise NodetoolsError("account list accepts an optional ID from 1 to 16")
        uri = "/redfish/v1/Managers/iDRAC.Embedded.1/Oem/Dell/DellAttributes/iDRAC.Embedded.1"
        attrs = (device.redfish.get(uri) or {}).get("Attributes") or {}
        ids = sorted(int(m[1]) for k in attrs if (m := re.fullmatch(r"Users\.([0-9]+)\.UserName", k)))
        if not ids or (name and int(name) not in ids):
            raise TransportError("iDRAC user inventory unavailable for requested selection")
        lines = []
        for i in ids:
            prefix = f"Users.{i}."
            user = attrs[prefix+"UserName"]
            if (name and str(i) != name) or (not name and not user):
                continue
            fields = " ".join(f"{k}={attrs.get(prefix+k, '-')}"
                              for k in ("Enable", "Role", "IpmiLanPrivilege", "SolEnable"))
            lines.append(f"account={i} user={user or '<empty>'} {fields.strip()}")
        return lines or ["No named iDRAC accounts"]
    if not name:
        raise NodetoolsError("account role requires an explicit account ID")
    ident=name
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
    return [f"account={ident} "+line for line in lines]
