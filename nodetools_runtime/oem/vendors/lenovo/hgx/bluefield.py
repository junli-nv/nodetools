"""Lenovo HGX BlueField NIC attributes from nodebf3.lenovo."""
from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.subjects import bios, common

SYSTEM = "/redfish/v1/Systems/1"
TARGETS = {
    "NvidiaNetworkAdapter__Slot2Port1_InternalCpuModel": "SEPARATEHOST",
    "NvidiaNetworkAdapter__Slot2Port1_InternalCpuOffloadEngine": "Disabled",
    "NvidiaNetworkAdapter__Slot2Port1_NetworkLinkType": "Ethernet",
    "NvidiaNetworkAdapter__Slot2Port2_InternalCpuModel": "SEPARATEHOST",
    "NvidiaNetworkAdapter__Slot2Port2_InternalCpuOffloadEngine": "Disabled",
    "NvidiaNetworkAdapter__Slot2Port2_NetworkLinkType": "Ethernet",
}


def configure(adapter, device, preview=False):
    if (device.role != "compute" or device.vars.get("platform") != "hgx"
            or device.vars.get("oem") != "lenovo" or device.vars.get("system_id", "1") != "1"):
        raise CapUnsupported("BlueField NIC mode requires a Lenovo HGX host system")
    parent = SYSTEM + "/Bios"
    active = common.resource(device, parent, required=True)
    attrs = active.get("Attributes") or {}
    missing = [key for key in TARGETS if not isinstance(attrs.get(key), str)]
    if missing:
        raise CapUnsupported("BlueField BIOS fields unavailable: " + ", ".join(missing))
    advertised = ((active.get("@Redfish.Settings") or {}).get("SettingsObject") or {}).get("@odata.id")
    target = advertised if advertised is not None else parent + "/Pending"
    if not isinstance(target, str) or not target.startswith(parent + "/") or ".." in target.split("/"):
        raise CapUnsupported("invalid BlueField BIOS settings target")
    staged = common.resource(device, target, required=True).get("Attributes") or {}
    changes = {key: value for key, value in TARGETS.items() if staged.get(key, attrs[key]) != value}
    lines = [f"{key} active={attrs[key]} pending={staged.get(key, 'NA')} target={value}"
             for key, value in TARGETS.items()]
    if changes and not preview:
        bios.stage_flat_base(device, target, changes)
    state = "Preview" if preview else "Staged and verified" if changes else "Already configured"
    lines.append(state + ": BlueField NIC mode. Reboot separately to activate.")
    return [adapter._label(device, line) for line in lines]


def status(adapter, device):
    if device.vars.get("system_id", "1") != "1":
        raise CapUnsupported("BlueField status requires the host system")
    attrs = common.resource(device, SYSTEM + "/Bios", required=True).get("Attributes") or {}
    lines = [f"{key}={value}" for key, value in sorted(attrs.items())
             if any(token in key for token in ("NetworkLinkType", "InternalCpuOffloadEngine", "InternalCpuModel"))]
    if not lines:
        raise CapUnsupported("no BlueField BIOS fields reported")
    return [adapter._label(device, line) for line in lines]
