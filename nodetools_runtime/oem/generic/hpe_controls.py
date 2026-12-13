"""Read-only resource validation for the sampled HPE DL380 Gen11."""
import re

from ...errors import CapUnsupported
from ...subjects import common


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
