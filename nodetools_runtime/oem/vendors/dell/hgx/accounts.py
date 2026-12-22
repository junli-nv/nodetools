"""Dell HGX iDRAC local accounts."""
import re
from nodetools_runtime.config import DEFAULT_REDFISH_TIMEOUT
from nodetools_runtime.transport.redfish import Redfish
from nodetools_runtime.transport.ipmi import Ipmi
from nodetools_runtime.errors import AuthError, WriteRedirect, TransportTimeout, CapUnsupported, NodetoolsError, TransportError


URI = "/redfish/v1/Managers/iDRAC.Embedded.1/Oem/Dell/DellAttributes/iDRAC.Embedded.1"
BASE = "/redfish/v1/AccountService/Accounts"
ADMIN = {"Role": "Administrator", "IpmiLanPrivilege": "Administrator", "SolEnable": "Enabled"}


def account(adapter,device,operation,name=None,value=None):
    if (device.role!="compute" or device.vars.get("platform")!="hgx"
            or device.vars.get("oem")!="dell"):
        raise CapUnsupported("Dell account roles require an HGX compute node")
    if operation not in ("list","role","password"):
        raise CapUnsupported("Dell supports list, role and password")
    if operation == "list":
        if value is not None or (name is not None and not re.fullmatch(r"(?:[1-9]|1[0-6])", name)):
            raise NodetoolsError("account list accepts an optional ID from 1 to 16")
        attrs = (device.redfish.get(URI) or {}).get("Attributes") or {}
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
        raise NodetoolsError("account role/password requires a username or ID")
    if operation == "role" and value not in (None, "Administrator"):
        raise NodetoolsError("Dell role update requires Administrator")
    if operation == "password" and (not value or not value.isprintable()):
        raise NodetoolsError("provide a nonempty password without control characters")
    rf = device.redfish
    rf.use_identity_encoding()
    attrs = (rf.get(URI) or {}).get("Attributes") or {}
    users = {m[1]: v for k, v in attrs.items() if (m := re.fullmatch(r"Users\.(\d+)\.UserName", k))}
    matches = [i for i, user in users.items() if user and (i == name if name.isdecimal() else user == name)]
    if len(matches) != 1 or not 2 <= int(matches[0]) <= 16:
        raise NodetoolsError("expected one named nonreserved iDRAC account (ID 2-16)")
    ident = matches[0]
    user = users[ident]
    if list(users.values()).count(user) != 1 or (name.isdecimal() and name in users.values() and user != name):
        raise NodetoolsError("ambiguous iDRAC account")
    prefix = f"Users.{ident}."
    if value is None:
        return [f"account={ident} user={user} Role={attrs.get(prefix+'Role', '-')}"]
    if attrs.get(prefix+"Enable") != "Enabled":
        raise CapUnsupported("account disabled or state unknown; no change")
    if operation == "password":
        return password(device, ident, user, value)
    desired = {prefix+k: v for k, v in ADMIN.items()}
    if not desired.keys() <= attrs.keys():
        raise CapUnsupported("incomplete iDRAC privilege attributes")
    delta = {k: v for k, v in desired.items() if attrs[k] != v}
    if delta:
        from nodetools_runtime.subjects.common import patch_and_confirm
        require_etag(rf, URI)

        def confirmed():
            after = (rf.get(URI) or {}).get("Attributes") or {}
            if after.get(prefix+"UserName") != user or after.get(prefix+"Enable") != "Enabled":
                raise TransportError("account changed during role update; inspect account list")
            return all(after.get(k) == v for k, v in desired.items())

        patch_and_confirm(device, URI, delta, confirmed, inspect_command=f"nodebmc {device.name} account list")
    result = "verified" if delta else "unchanged"
    return [f"account={ident} user={user} Role=Administrator IpmiLanPrivilege=Administrator SolEnable=Enabled ({result})"]


def require_etag(rf, path):
    if not rf._etags.get(rf.url(path)):
        raise CapUnsupported("missing iDRAC account ETag; no change")


def ipmi_failure(exc):
    text = str(exc).casefold()
    if "ipmitool not found" in text:
        return "ipmitool not found on management host"
    if "deadline exceeded" in text:
        return "node deadline exceeded during IPMI verification"
    if isinstance(exc, TransportTimeout) or "timed out" in text or "timeout" in text:
        return "IPMI request timed out; check UDP 623 and return path"
    if "insufficient privilege" in text or "unauthorized role" in text:
        return "IPMI privilege insufficient; check account and channel limits"
    if isinstance(exc, AuthError) or any(k in text for k in (
            "authentication failed", "invalid user name", "unauthorized name", "password invalid")):
        return "IPMI authentication failed; check IPMI account credentials"
    if "rmcp+" in text:
        return "Unable to establish IPMI v2 / RMCP+ session; check UDP 623, credentials and channel limits"
    return "IPMI verification failed; check UDP 623 and account privileges separately"


def password(device, ident, user, value):
    rf = device.redfish
    path = BASE + "/" + ident

    def matches(client):
        row = client.get(path) or {}
        return (row.get("@odata.id") == path and str(row.get("Id")) == ident
                and row.get("UserName") == user and row.get("Enabled") is True)

    if not matches(rf):
        raise CapUnsupported("AccountService identity or enabled state mismatch; no change")
    require_etag(rf, path)
    # iDRAC can take longer than the default read timeout to update credentials.
    # The shared transport still caps the request at the node deadline.
    opts = getattr(device, "options", None)
    extra = {}
    if (rf.timeout == DEFAULT_REDFISH_TIMEOUT and not getattr(opts, "timeout_explicit", False)
            and not getattr(device, "vars", {}).get("redfish_timeout")
            and not getattr(device, "vars", {}).get("timeout")):
        extra["timeout"] = max(20, rf.timeout)
    label = rf.debug_label
    try:
        rf.debug_label = None
        code, _ = rf.patch(path, {"Password": value}, etag_source=path, **extra)
    except AuthError as exc:
        status = re.search(r"returned (401|403)$", str(exc))
        reason = "HTTP " + status[1] if status else "authentication or authorization error"
        raise AuthError(f"account={ident} password PATCH rejected ({reason}); check iDRAC access") from None
    except WriteRedirect:
        raise WriteRedirect(f"account={ident} password PATCH redirect refused; no replay") from None
    except Exception as exc:
        cause = exc.__cause__ or exc
        if isinstance(exc, TransportTimeout) or isinstance(cause, TimeoutError):
            reason = "timeout"
        elif isinstance(exc, TransportError) and str(exc).startswith("deadline exceeded before PATCH"):
            raise TransportTimeout("deadline exceeded before password PATCH; no write sent") from None
        else:
            reason = type(cause).__name__
        raise TransportError(f"account={ident} password PATCH unconfirmed ({reason}); "
                             "verify iDRAC job and login before retrying; no automatic retry") from None
    finally:
        rf.debug_label = label
    if code not in (200, 204):
        raise TransportError(f"password PATCH HTTP {code}; change unverified, inspect before retrying")
    client = Redfish(device.address, user, value, timeout=rf.timeout, verify=rf.verify,
                     connect_timeout=rf.connect_timeout)
    try:
        client.set_deadline(rf._deadline)
        verified = matches(client)
    except Exception:
        verified = False
    finally:
        client.close()
    if not verified:
        raise TransportError("password PATCH accepted; Redfish login unverified, IPMI skipped; do not retry blindly")
    summary = f"account={ident} password PATCH accepted; Redfish login verified"
    try:
        ipmi = Ipmi(device.address, user, value, use_env=True)
        ipmi.set_deadline(rf._deadline)
        ipmi.run("power", "status")
    except Exception as exc:
        raise TransportError(summary + "; IPMI status failed: " + ipmi_failure(exc)) from None
    return [summary + "; IPMI status verified"]
