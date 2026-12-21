"""Set the next boot device on compute nodes."""

import re

from ..errors import CapUnsupported, TransportError
from . import common

TARGETS = {"pxe": "Pxe", "disk": "Hdd", "bios": "BiosSetup", "cdrom": "Cd"}
SYSTEMS = common.SYSTEMS


def collect(device, action, options):
    backend = getattr(options, "backend", None)
    action = (action or "").strip().lower()
    persistent = getattr(options, "boot_persistent", False)
    if action == "clear" or persistent:
        if backend != "redfish" or (persistent and action not in ("pxe", "disk", "cdrom")):
            raise CapUnsupported("invalid persistent or clear boot request")
        system_id = device.vars.get("system_id") or getattr(device.odm, "read_system_id", None)
        enabled = "Disabled" if action == "clear" else "Continuous"
        target = _override(device, action, system_id, enabled)
        result = "Boot override cleared" if action == "clear" else "Continuous boot target: " + target
        return [f"{device.name}: {result} (verified via Redfish)"]
    if action not in TARGETS:
        raise CapUnsupported(f"unsupported boot device {action!r}")
    if backend is None:
        return device.odm.boot(device, action)
    setup_mode = getattr(device.odm, "bios_setup_boot_mode", None) if action == "bios" else None
    mode = setup_mode(device) if setup_mode else None
    if backend == "ipmi":
        ipmi = common.require_ipmi(device, options, write=True)
        if mode == "UEFI":
            ipmi.run("chassis", "bootdev", action, "options=efiboot")
            flags = ipmi.run("chassis", "bootparam", "get", "5")
            match = re.search(r"^Boot parameter data:\s*([0-9a-f]{10})\s*$", flags, re.I | re.M)
            if not match:
                raise TransportError("IPMI did not return BIOS setup boot flags")
            data = bytes.fromhex(match[1])
            # Valid and EFI bits set, persistent bit clear, selector 6 (BIOS Setup).
            if data[0] & 0xe0 != 0xa0 or data[1] & 0x3c != 0x18:
                raise TransportError("IPMI did not confirm a one-time UEFI BIOS setup override")
            return [f"{device.name}: One-time UEFI BIOS setup verified via IPMI"]
        output = ipmi.run("chassis", "bootdev", action)
        lines = output.strip().splitlines() or [f"One-time boot target accepted via IPMI: {action}"]
        return [f"{device.name}: {line}" for line in lines]
    system_id = device.vars.get("system_id") or getattr(device.odm, "read_system_id", None)
    target = redfish_once(device, action, system_id, mode=mode)
    return [f"{device.name}: One-time boot target accepted via Redfish: {target}"]


def redfish_once(device, action, system_id=None, *, mode=None):
    return _override(device, action, system_id, "Once", mode)


def _override(device, action, system_id, enabled, mode=None):
    path = common.system_path(device, system_id)
    resource = common.resource(device, path, required=True)
    resolver = getattr(device.odm, "boot_override_resource", None)
    if resolver:
        path, resource = resolver(device, path, resource)
    state = resource.get("Boot") or {}
    target = TARGETS.get(action)
    if target and target not in (state.get("BootSourceOverrideTarget@Redfish.AllowableValues") or ()):
        raise CapUnsupported("BMC does not advertise boot target " + target)
    modes = state.get("BootSourceOverrideEnabled@Redfish.AllowableValues")
    if modes is not None and enabled not in modes:
        raise CapUnsupported(f"BMC does not advertise the {enabled} boot override")
    if enabled != "Once" and state.get("BootSourceOverrideEnabled") not in ("Once", "Continuous", "Disabled"):
        raise CapUnsupported("cannot verify current boot override")
    override = {"BootSourceOverrideEnabled": enabled}
    if target:
        override["BootSourceOverrideTarget"] = target
    if mode is not None:
        supported = state.get("BootSourceOverrideMode@Redfish.AllowableValues")
        if supported is not None and mode not in supported:
            raise CapUnsupported("BMC does not advertise boot override mode " + mode)
        override["BootSourceOverrideMode"] = mode
    if enabled != "Once" and all(state.get(k) == v for k, v in override.items()):
        return target
    common.require_write_success(path, common.patch(device, path, {"Boot": override}, etag_source=path))
    if mode is not None or resolver or enabled != "Once":
        readback = common.resource(device, path, required=True).get("Boot") or {}
        if any(readback.get(key) != value for key, value in override.items()):
            raise TransportError(f"Redfish did not confirm {enabled} boot override. Check before reboot")
    return target
