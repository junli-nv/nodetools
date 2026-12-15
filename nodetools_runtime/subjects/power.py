"""Power state and control for compute trays, NVSwitches, and power shelves."""

from ..errors import CapUnsupported, TransportError
from . import common, firmware

PS_SYSTEM = "system"
_RESET = {"on": "On", "off": "ForceOff", "cycle": "PowerCycle"}
_READ = ("", "status", "check", "read")


def _normalize(action):
    action = (action or "").strip().lower()
    return "status" if action in _READ else action


_STATES = {
    "on": "On",
    "off": "Off",
    "poweringon": "PoweringOn",
    "poweringoff": "PoweringOff",
    "paused": "Paused",
    "unknown": "Unknown",
}


def host_status(name, state):
    """Render Redfish and ipmitool chassis states using the same spelling."""
    state = str(state or "").strip().lower()
    prefix = "chassis power is "
    if state.startswith(prefix):
        state = state[len(prefix):].strip()
    return ["{}: {}".format(name, _STATES.get(state, "N/A"))]


def _redfish_power_source(device, system_id):
    if system_id:
        return common.resource(device, common.system_path(device, system_id), required=True)
    members = dict(firmware.collection(device, common.SYSTEMS, required=True))
    systems = list(members.values())
    if len(systems) == 1:
        return systems[0]
    reporting = [
        data for data in systems
        if str(data.get("PowerState") or "").strip().lower() in _STATES
        and str(data.get("SystemType") or "").strip().lower() in ("", "physical")
    ]
    if len(reporting) == 2:
        from ..oem import compute_host
        if host := compute_host(members):
            return host
    if len(reporting) != 1:
        raise CapUnsupported("cannot identify one Redfish host with a power state; configure system_id")
    return reporting[0]


def collect(device, action, options):
    action = _normalize(action)
    if device.role == "nvswitch":
        return device.odm.nvswitch_power(device, action)
    if device.role == "powershelf":
        return device.odm.powershelf_power(device, action)
    backend = getattr(options, "backend", None)
    if backend is None:
        return device.odm.power(device, action)
    if action not in ("status", "on", "off", "reset", "cycle"):
        raise CapUnsupported(f"unsupported power action {action!r} for backend {backend}")
    if backend == "ipmi":
        client = common.require_ipmi(device, options, write=action != "status")
        try:
            output = client.power(action)
        except TransportError as exc:
            if action != "status":
                raise
            if getattr(options, "diagnose_ipmi", False):
                from .management import ipmi_state
                from ..errors import NodetoolsError
                try:
                    disabled = not ipmi_state(device)[1]
                except (NodetoolsError, OSError, ValueError):
                    disabled = False
                if disabled:
                    raise type(exc)(
                        f"{exc}; IPMI over LAN is disabled. Check nodebmc {device.name} ipmi "
                        "or use status --backend redfish") from None
            raise type(exc)(
                "{}; IPMI status query failed; compare with status --backend redfish "
                "(a separate management protocol)".format(exc)
            ) from None
        if action == "status":
            return host_status(device.name, output)
        return [f"{device.name}: {output.strip() or 'Accepted via IPMI'}"]
    system_id = device.vars.get("system_id") or getattr(device.odm, "read_system_id", None)
    if action == "status":
        data = _redfish_power_source(device, system_id)
        return host_status(device.name, data.get("PowerState"))
    path = common.system_path(device, system_id)
    data = common.resource(device, path, required=True)
    reset = ("ForceRestart",) if action == "reset" else (_RESET[action],)
    accepted = common.reset_system(device, path, data, reset)
    return [f"{device.name}: Accepted {accepted} via Redfish"]


def _reset_lines(device, path, action):
    status, body = common.post(
        device, path, {"ResetType": _RESET[action]}
    )
    text = common.jq_out(body)
    return ["{}: {}".format(device.name, text)] if text else []


def _powershelf(device, action):
    base = "/redfish/v1/Systems/" + PS_SYSTEM
    if action in _RESET:
        return _reset_lines(device, base + "/Actions/ComputerSystem.Reset", action)
    chassis = common.resource(device, "/redfish/v1/Chassis", required=True)
    lines = []
    for oid in common.member_ids(chassis):
        data = device.redfish.get(oid)
        if isinstance(data, dict) and "error" not in data:
            lines.append(
                "{}: {},{}".format(
                    device.name, data.get("SerialNumber", ""), data.get("PowerState", "")
                )
            )
    return lines
