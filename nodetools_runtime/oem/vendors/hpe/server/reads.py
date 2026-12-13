"""Physical host MAC and persistent boot-order reads for HPE iLO 6."""
import re

from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.subjects import firmware
from nodetools_runtime.oem.vendors.hpe.server.controls import path
from nodetools_runtime.oem.vendors.hpe.server.controls import resource


def macs(device):
    uri = path(device, "Systems", "system_id", "/EthernetInterfaces")
    rows, seen, ids = [], set(), set()
    for member, data in firmware.collection(device, uri, required=True):
        ident = data.get("Id")
        mac = data.get("PermanentMACAddress") or data.get("MACAddress")
        raw = re.sub("[:-]", "", str(mac or "")).lower()
        if (not re.fullmatch("[0-9a-f]{12}", raw) or raw in ("0"*12, "f"*12)
                or int(raw[:2], 16) & 1 or raw in seen or not ident or ident in ids
                or str(data.get("@odata.id", member)).rstrip("/") != member.rstrip("/")):
            raise CapUnsupported("invalid or duplicate HPE host Ethernet interface/MAC")
        seen.add(raw)
        ids.add(ident)
        rows.append(str(ident) + "," + ":".join(raw[i:i+2] for i in range(0,12,2)))
    if not rows:
        raise CapUnsupported("HPE returned no physical host Ethernet interfaces")
    return rows


def bootorder(device):
    uri = path(device, "Systems", "system_id")
    system = resource(device, uri)
    boot = system.get("Boot") or {}
    order = boot.get("BootOrder")
    if not isinstance(order, list) or not order or len(set(order)) != len(order):
        raise CapUnsupported("HPE persistent boot order is empty or duplicated")
    options = {}
    for _, data in firmware.collection(device, uri + "/BootOptions", required=True):
        ref = data.get("BootOptionReference")
        if not ref or ref in options:
            raise CapUnsupported("invalid or duplicate HPE boot option")
        options[ref] = data
    if any(ref not in options for ref in order):
        raise CapUnsupported("HPE boot order references missing BootOptions")
    return ["{}\t{}\t{}".format(ref, options[ref].get("DisplayName") or "-",
                               options[ref].get("UefiDevicePath") or "-") for ref in order]


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.generic.hpe_reads', (), alias=True)
