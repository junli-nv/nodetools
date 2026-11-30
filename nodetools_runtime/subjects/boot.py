"""Set the next boot device on compute nodes."""

from ..errors import CapUnsupported
from . import common

TARGETS = {"pxe": "Pxe", "disk": "Hdd", "bios": "BiosSetup", "cdrom": "Cd"}
SYSTEMS = common.SYSTEMS


def collect(device, action, options):
    backend = getattr(options, "backend", None)
    if backend is None:
        return device.odm.boot(device, action)
    action = (action or "pxe").strip().lower() or "pxe"
    if action not in TARGETS:
        raise CapUnsupported(f"unsupported boot device {action!r}")
    if backend == "ipmi":
        output = common.require_ipmi(device, options, write=True).run("chassis", "bootdev", action)
        lines = output.strip().splitlines() or [f"One-time boot target accepted via IPMI: {action}"]
        return [f"{device.name}: {line}" for line in lines]
    system_id = device.vars.get("system_id") or getattr(device.odm, "read_system_id", None)
    target = redfish_once(device, action, system_id)
    return [f"{device.name}: One-time boot target accepted via Redfish: {target}"]


def redfish_once(device, action, system_id=None):
    target = TARGETS[action]
    path = common.system_path(device, system_id)
    state = common.resource(device, path, required=True).get("Boot") or {}
    if target not in (state.get("BootSourceOverrideTarget@Redfish.AllowableValues") or ()):
        raise CapUnsupported("BMC does not advertise one-time boot target " + target)
    modes = state.get("BootSourceOverrideEnabled@Redfish.AllowableValues")
    if modes is not None and "Once" not in modes:
        raise CapUnsupported("BMC does not advertise the Once boot override")
    common.require_write_success(path, common.patch(device, path, {
        "Boot": {"BootSourceOverrideEnabled": "Once", "BootSourceOverrideTarget": target},
    }, etag_source=path))
    return target
