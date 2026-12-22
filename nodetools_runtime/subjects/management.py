"""BMC controls and serial number queries."""

from ..errors import CapUnsupported, TransportError
from . import boot_nics, common, firmware


def managed_by(system):
    links = common.member_ids({"Members": (system.get("Links") or {}).get("ManagedBy")})
    prefix = "/redfish/v1/Managers/"
    return {path for value in links if (path := boot_nics.local_link(value))
            and path.startswith(prefix) and "/" not in path[len(prefix):]}


def manager(device, *, discovery=None):
    managers = list(firmware.collection(device, "/redfish/v1/Managers"))
    if len(managers) == 1:
        return managers[0]
    controllers = [(path, data) for path, data in managers if data.get("ManagerType") == "BMC"]
    if len(controllers) == 1:
        return controllers[0]
    selected = getattr(device, "vars", {}).get("system_id")
    for system_id in (selected,) if selected else ("1", "system"):
        system = firmware.link("/redfish/v1/Systems/" + system_id)
        linked = [
            (path, data) for path, data in controllers
            if system in common.member_ids({"Members": (data.get("Links") or {}).get("ManagerForServers")})
        ]
        if len(linked) == 1:
            return linked[0]
        if len(linked) > 1:
            break
    if controllers and (selected or getattr(device, "role", None) == "compute"):
        from .. import oem

        ident = selected or getattr(oem.for_device(device), "read_system_id", None)
        if ident:
            system = firmware.link("/redfish/v1/Systems/" + ident)
            paths = managed_by(common.resource(device, system))
            linked = [(path, data) for path, data in controllers if path in paths]
            if len(linked) == 1:
                return linked[0]
    if discovery and not selected and len(controllers) == 2 and getattr(device, "role", None) == "compute":
        from ..oem import compute_host, host_manager_candidate
        if discovery == "ipmi-read" or host_manager_candidate(dict(controllers)):
            host = compute_host(dict(firmware.collection(device, common.SYSTEMS)))
        else:
            host = None
        if host:
            paths = managed_by(host)
            for path, data in controllers:
                if paths == {path}:
                    return path, data
    if managers:
        raise CapUnsupported("could not identify a unique host BMC")
    return None, {}


def ipmi_state(device, *, mode=None):
    selected = device.vars.get("manager_id")
    if selected:
        prefix = "/redfish/v1/Managers/"
        path = boot_nics.local_link(prefix + selected)
        if not path or path.rsplit("/", 1)[0] + "/" != prefix:
            raise CapUnsupported("invalid manager_id")
    else:
        path, _ = manager(device, discovery=mode)
    if not path:
        raise CapUnsupported("no Redfish manager")
    data = common.resource(device, path + "/NetworkProtocol", required=True)
    ipmi = data.get("IPMI")
    state = ipmi.get("ProtocolEnabled") if isinstance(ipmi, dict) else None
    if not isinstance(state, bool):
        raise CapUnsupported("IPMI over LAN state unavailable")
    return path, state


def ipmi_lan(device, value):
    from .. import oem
    path, current = ipmi_state(device, mode="ipmi-read" if value is None else "ipmi-write")
    if value is None:
        return ["IPMI over LAN " + ("Enabled" if current else "Disabled")]
    if value not in ("enable", "disable") or device.role != "compute":
        raise CapUnsupported("expected enable or disable for a compute node")
    manager_data = common.resource(device, path, required=True)
    links = manager_data.get("Links") or {}
    servers = links.get("ManagerForServers") or []
    if manager_data.get("ManagerType") != "BMC" or len(servers) != 1:
        raise CapUnsupported("expected a dedicated host BMC")
    system = boot_nics.local_link(servers[0].get("@odata.id", ""))
    prefix = "/redfish/v1/Systems/"
    if (not system or system.rsplit("/", 1)[0] + "/" != prefix
            or device.vars.get("system_id", system.split("/")[-1]) != system.split("/")[-1]):
        raise CapUnsupported("system_id does not match BMC")
    data = common.resource(device, system, required=True)
    if managed_by(data) != {path}:
        raise CapUnsupported("ambiguous system manager")
    device.identity = {"manufacturer": data.get("Manufacturer"), "model": data.get("Model")}
    enabled = value == "enable"
    adapter = oem.for_device(device)
    detail = adapter.set_ipmi_lan(device, path, current, enabled)
    if ipmi_state(device, mode="ipmi-write") != (path, enabled):
        raise TransportError("IPMI over LAN state not confirmed, check nodebmc ipmi")
    if enabled:
        try:
            device.ipmi.power("status")
        except TransportError as exc:
            explain = getattr(adapter, "ipmi_verification_error", None)
            if not explain:
                raise
            raise type(exc)(explain(exc)) from None
    status = "IPMI over LAN {} ({})".format(
        "Enabled" if enabled else "Disabled", "unchanged" if current == enabled else "updated")
    return [status, detail] if detail else [status]


def bmc(device, action, value=None, reset_type=None):
    if action == "ipmi":
        return ipmi_lan(device, value)
    from nodetools_runtime.core import model
    from nodetools_runtime import oem
    selected = getattr(device, "vars", {}).get("manager_id")
    if not selected and action in ("info", "time") and value is None:
        adapter = getattr(device, "odm", None) or (oem.for_device(device, configured_read=True)
                  if isinstance(device, model.Device) else None)
        selected = getattr(adapter, "read_manager_id", None)
    path, data = None, {}
    if selected:
        base = "/redfish/v1/Managers/"
        target = boot_nics.local_link(base + selected)
        if not target or target.rsplit("/", 1)[0] + "/" != base:
            raise CapUnsupported("invalid Redfish manager_id")
        strict = action == "reset" or value is not None
        data = common.resource(device, target, required=strict)
        if data and (action != "time" or value is not None or data.get("DateTime")):
            path = target
    if path is None:
        read_host = not selected and action in ("info", "time") and value is None
        path, data = manager(device, discovery="host-read" if read_host else None)
    if action == "info":
        if not path:
            return device.ipmi.run("mc", "info").splitlines()
        return ["{} {}".format(key, data[key]) for key in
                ("Manufacturer", "Model", "FirmwareVersion", "DateTime", "DateTimeLocalOffset")
                if data.get(key) is not None]
    if action == "time":
        if value is None:
            return [data["DateTime"]] if data.get("DateTime") else device.ipmi.run("sel", "time", "get").splitlines()
        if not path:
            raise CapUnsupported("setting time requires a Redfish Manager")
        common.require_write_success(path, device.redfish.patch(
            path, {"DateTime": value.isoformat()}, etag_source=path))
        return ["BMC time update accepted"]
    if action == "reset":
        descriptor = (data.get("Actions") or {}).get("#Manager.Reset")
        if not descriptor:
            if selected or reset_type:
                raise CapUnsupported("selected Manager does not advertise Manager.Reset")
            device.ipmi.run("mc", "reset", "cold")
        else:
            target, descriptor = common.action_target(data, "Manager.Reset", path)
            allowed = descriptor.get("ResetType@Redfish.AllowableValues")
            if allowed is None and descriptor.get("@Redfish.ActionInfo"):
                info = common.resource(device, firmware.link(descriptor["@Redfish.ActionInfo"]), required=True)
                allowed = next((p.get("AllowableValues") for p in info.get("Parameters", [])
                                if p.get("Name") == "ResetType"), [])
            candidates = (reset_type,) if reset_type else ("GracefulRestart", "ForceRestart")
            reset = next((method for method in candidates if method in (allowed or [])), None)
            if not reset:
                raise CapUnsupported("BMC did not advertise a supported Manager.Reset method")
            common.require_write_success(target, device.redfish.post(target, {"ResetType": reset}))
        return ["BMC reset accepted"]
    raise CapUnsupported("unknown BMC action")


def fru(device):
    if getattr(device, "role", None) == "powershelf":
        from .. import oem
        adapter = getattr(device, "odm", None) or oem.for_device(device)
        if (getattr(device, "vars", {}).get("chassis_id")
                or getattr(adapter, "read_management_fixed", False)):
            for path, data in firmware.read_collection(device, "Chassis"):
                if data.get("SerialNumber"):
                    yield "Chassis {} serial={}".format(
                        data.get("Model") or path.rsplit("/", 1)[-1], data["SerialNumber"])
                    return
    have_system = False
    systems = list(firmware.read_collection(device, "Systems"))
    for path, data in systems:
        serial = data.get("SerialNumber")
        if serial:
            have_system = True
            name = data.get("Model") or path.rsplit("/", 1)[-1]
            if len(systems) > 1 and data.get("Model"):
                name = "{} [{}]".format(name, path.rstrip("/").rsplit("/", 1)[-1])
            yield "System {} serial={}".format(name, serial)
    if have_system:
        return
    for line in device.ipmi.run("fru", "print", "0").splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "Product Serial" and value.strip():
            yield "System serial={}".format(value.strip())
