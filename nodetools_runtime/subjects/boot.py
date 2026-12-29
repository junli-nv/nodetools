"""Set the next boot device on compute nodes."""

import re

from ..errors import CapUnsupported, TransportError
from . import common

TARGETS = {"pxe": "Pxe", "disk": "Hdd", "bios": "BiosSetup", "cdrom": "Cd"}
SYSTEMS = common.SYSTEMS


# IPMI boot flags, parameter 5, byte 2 bits 5:2.
_SELECTORS = {"pxe": 0x04, "disk": 0x08, "cdrom": 0x14, "bios": 0x18}


class BootUnconfirmed(TransportError):
    """A boot write succeeded but verification failed. Do not issue a second write."""


def _setup_mode(device, action):
    resolver = getattr(device.odm, "bios_setup_boot_mode", None) if action == "bios" else None
    return resolver(device) if resolver else None


def _use_efi(device, action):
    if action not in ("pxe", "disk", "cdrom"):
        return False
    # Scan templates are shared across hosts. Use only this node's mode or OEM policy.
    mode = (getattr(device, "identity", None) or {}).get("boot_mode")
    if not mode:
        resolver = getattr(device.odm, "ipmi_boot_mode", None)
        mode = resolver(device) if resolver else None
    return str(mode).casefold() == "uefi"


def ipmi_once(device, ipmi, action, *, mode=None):
    uefi = _use_efi(device, action) if mode is None else mode == "UEFI"
    options = ("options=efiboot",) if uefi else ()
    ipmi.run("chassis", "bootdev", action, *options)
    try:
        flags = ipmi.run("chassis", "bootparam", "get", "5")
    except TransportError as exc:
        raise BootUnconfirmed(f"IPMI {action} sent, boot flags readback failed: {exc}") from exc
    matches = re.findall(r"^[ \t]*Boot parameter data:[ \t]*((?:[0-9a-f]{2}[ \t]*){5})\r?$",
                         flags or "", re.I | re.M)
    if len(matches) != 1:
        raise BootUnconfirmed(f"IPMI {action} sent, missing or ambiguous boot flags")
    data = bytes.fromhex(matches[0])
    label = "BIOS setup" if action == "bios" else action
    expected = 0xa0 if uefi else 0x80
    prefix = "UEFI " if uefi else ""
    if data[0] & 0xe0 != expected or data[1] & 0x3c != _SELECTORS[action]:
        raise BootUnconfirmed(f"IPMI did not confirm a one-time {prefix}{label} override")
    return f"One-time {prefix}{label} verified via IPMI"


def collect(device, action, options):
    backend = getattr(options, "backend", None)
    action = (action or "").strip().lower()
    requested = getattr(options, "boot_mode", "auto")
    if requested not in ("auto", "uefi", "legacy"):
        raise CapUnsupported("invalid boot mode")
    mode = {"uefi": "UEFI", "legacy": "Legacy"}.get(requested)
    if mode is not None:
        if action not in ("pxe", "disk", "cdrom"):
            raise CapUnsupported("--mode uefi or legacy requires pxe, disk or cdrom")
        backend = backend or "ipmi"
    persistent = getattr(options, "boot_persistent", False)
    if action == "clear" or persistent:
        if backend != "redfish" or (persistent and action not in ("pxe", "disk", "cdrom")):
            raise CapUnsupported("invalid persistent or clear boot request")
        system_id = device.vars.get("system_id") or getattr(device.odm, "read_system_id", None)
        enabled = "Disabled" if action == "clear" else "Continuous"
        target = _override(device, action, system_id, enabled, mode)
        result = "Boot override cleared" if action == "clear" else "Continuous boot target: " + target
        return [f"{device.name}: {result} (verified via Redfish)"]
    if action not in TARGETS:
        raise CapUnsupported(f"unsupported boot device {action!r}")
    if action == "cdrom" and mode is None and (backend is None or getattr(options, "boot_default_backend", False)):
        optical = getattr(device.odm, "virtual_cd_once", None)
        if optical:
            if device.address in getattr(options, "shared_bmc_addresses", ()):
                raise CapUnsupported("cannot select virtual media on a shared BMC")
            return optical(device)
    if backend is None:
        return device.odm.boot(device, action)
    if backend == "ipmi":
        ipmi = common.require_ipmi(device, options, write=True)
        output = ipmi_once(device, ipmi, action, mode=mode)
        lines = output.strip().splitlines() or [f"One-time boot target accepted via IPMI: {action}"]
        return [f"{device.name}: {line}" for line in lines]
    system_id = device.vars.get("system_id") or getattr(device.odm, "read_system_id", None)
    target = redfish_once(device, action, system_id, mode=mode)
    return [f"{device.name}: One-time boot target accepted via Redfish: {target}"]


def redfish_once(device, action, system_id=None, *, mode=None):
    return _override(device, action, system_id, "Once", mode or _setup_mode(device, action))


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
