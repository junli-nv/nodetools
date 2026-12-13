"""Read-only resource validation for the sampled HPE DL380 Gen11."""
import re

from ...errors import CapUnsupported, TransportError
from ...subjects import common, vm


def path(device, collection, key, suffix=""):
    ident = device.vars.get(key) or "1"
    if not re.fullmatch(r"[A-Za-z0-9_-]+", ident):
        raise CapUnsupported("invalid HPE resource selection")
    return "/redfish/v1/" + collection + "/" + ident + suffix


def resource(device, uri):
    data = common.resource(device, uri, required=True)
    if str(data.get("@odata.id", uri)).rstrip("/") != uri:
        raise CapUnsupported("HPE resource identity mismatch at " + uri)
    return data


def slots(device):
    base = path(device, "Managers", "manager_id", "/VirtualMedia")
    out = []
    for ident, expected in (("1", {"Floppy", "USBStick"}), ("2", {"CD", "DVD"})):
        uri = base + "/" + ident
        data = resource(device, uri)
        if (data.get("Id") != ident or set(data.get("MediaTypes") or []) != expected
                or not isinstance(data.get("Inserted"), bool)):
            raise CapUnsupported("unverified HPE virtual media layout at " + uri)
        out.append((uri, data))
    return out


def status(device):
    return [str(data["Id"]) + "\tinserted=" + str(data["Inserted"])
            + "\timage=" + str(data.get("ImageName") or data.get("Image") or "-")
            for _, data in slots(device)]


def identity(device):
    data = resource(device, path(device, "Systems", "system_id"))
    if (data.get("Manufacturer") != "HPE"
            or data.get("Model") != "ProLiant DL380 Gen11"):
        raise CapUnsupported("control requires an identified HPE ProLiant DL380 Gen11")


def media(device, action, options):
    if action == "status":
        return status(device)
    identity(device)
    if action not in ("insert", "eject"):
        raise CapUnsupported("HPE virtual media supports status/mount/eject")
    requested = getattr(options, "image", None)
    if getattr(options, "vm_user", None) or getattr(options, "vm_password", None):
        raise CapUnsupported("HPE HTTP(S) media does not accept separate share credentials")
    if requested or action == "insert":
        requested, _ = vm.image_source(options, "http", "https")
    uri, current = slots(device)[1]
    mounted = current.get("Image")
    if action == "insert":
        if current["Inserted"]:
            if mounted == requested:
                return status(device)
            raise CapUnsupported("HPE optical slot is occupied; eject the existing image explicitly")
        body = {"Image": requested, "Inserted": True, "WriteProtected": True}
        verb = "InsertMedia"
    else:
        if not current["Inserted"]:
            return status(device)
        if not requested or mounted != requested:
            raise CapUnsupported("HPE eject requires the exact currently mounted image URL")
        body, verb = {}, "EjectMedia"
    expected = uri + "/Actions/VirtualMedia." + verb
    target = ((current.get("Actions") or {}).get("#VirtualMedia." + verb) or {}).get("target")
    if target != expected:
        raise CapUnsupported("HPE virtual media action target mismatch")
    device.redfish.close()  # Obtain a fresh connection before the non-retried POST.
    require_write(device.redfish.post(target, body))
    actual = resource(device, uri)
    inserted = action == "insert"
    if (actual.get("Inserted") is not inserted
            or (inserted and actual.get("Image") != requested)):
        raise TransportError("HPE virtual media readback mismatch; check status before retrying")
    return status(device)

def require_write(result):
    """iLO can wrap success messages in an error-shaped HTTP 200 body."""
    code, body = result
    if not isinstance(code, int) or not 200 <= code < 300:
        raise TransportError("HPE write rejected (HTTP {})".format(code))
    if isinstance(body, dict) and "error" in body:
        error = body["error"]
        entries = error.get("@Message.ExtendedInfo") if isinstance(error, dict) else None
        messages = [entry.get("MessageId") for entry in entries
                    if isinstance(entry, dict)] if isinstance(entries, list) else []
        if (not messages or len(messages) != len(entries)
                or any(not isinstance(mid, str) or not mid.startswith("Base.")
                       or not mid.endswith(".Success") for mid in messages)):
            raise TransportError("HPE write is not confirmed: " + str(messages))
    return body
