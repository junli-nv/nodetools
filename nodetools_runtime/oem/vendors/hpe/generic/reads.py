"""Physical host MAC and persistent boot-order reads for HPE iLO 6."""

from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.subjects import firmware
from nodetools_runtime.oem.vendors.hpe.generic.controls import path
from nodetools_runtime.oem.vendors.hpe.generic.controls import resource


def macs(device):
    uri = path(device, "Systems", "system_id", "/EthernetInterfaces")
    rows = []
    for member, data in firmware.collection(device, uri, required=True):
        if str(data.get("@odata.id", member)).rstrip("/") != member.rstrip("/"):
            raise CapUnsupported("mismatched HPE host Ethernet resource")
        ident = data.get("Id") or member.rsplit("/", 1)[-1]
        mac = data.get("PermanentMACAddress") or data.get("MACAddress") or "NA"
        rows.append(f"{ident},{mac}")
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
