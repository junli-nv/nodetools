"""XE9780 policy and operating redundancy are distinct iDRAC resources."""
from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.subjects import common

SYSTEM = "/redfish/v1/Systems/System.Embedded.1"
MANAGER = "/redfish/v1/Managers/iDRAC.Embedded.1"
ATTR = MANAGER + "/Oem/Dell/DellAttributes/System.Embedded.1"
POWER = "/redfish/v1/Chassis/System.Embedded.1/PowerSubsystem"
KEY = "ServerPwr.1.PSRedPolicy"
MODES = {"max": "Not Redundant", "nm": "PSU Redundant", "failover": "A/B Grid Redundant"}
REGISTRY = "/redfish/v1/Registries/ManagerAttributeRegistry/ManagerAttributeRegistry.v1_0_0.json"


def resource(device, path):
    data = device.redfish.get(path)
    if not isinstance(data, dict) or data.get("@odata.id") != path:
        raise TransportError("missing or mismatched PSU resource " + path)
    return data


def policy(device):
    for field, expected in (("manager_id", "iDRAC.Embedded.1"), ("system_id", "System.Embedded.1"),
                            ("chassis_id", "System.Embedded.1")):
        if device.vars.get(field) not in (None, "", expected):
            raise CapUnsupported("PSU policy requires the host iDRAC and chassis")
    attrs = resource(device, ATTR)
    mode = (attrs.get("Attributes") or {}).get(KEY)
    if mode not in MODES.values():
        raise CapUnsupported("unknown iDRAC PSU policy")
    return mode


def read(device):
    mode = policy(device)
    power = resource(device, POWER)
    groups = power.get("PowerSupplyRedundancy") or []
    group = groups[0] if len(groups) == 1 and isinstance(groups[0], dict) else {}
    status = group.get("Status") or {}
    members = group.get("RedundancyGroup") or []
    paths = {item.get("@odata.id") for item in members if isinstance(item, dict)}
    expected = {POWER + "/PowerSupplies/PSU.Slot." + str(n) for n in range(1, 13)}
    if (paths != expected or len(members) != 12 or group.get("RedundancyGroup@odata.count", 12) != 12
            or not status.get("State") or not status.get("Health")):
        raise TransportError("incomplete PSU redundancy group")
    health = status["Health"]
    return [dict(id=name, kind=name.lower(), name=name, value=value, health=health,
                 source=source, unit="", estimated=False, available=True)
            for name, value, source in (("PSU_MODE", mode, ATTR), ("PSU_HEALTH", health, POWER),
                                        ("PSU_STATE", status["State"], POWER))]


def control(device, action, apply):
    system = resource(device, SYSTEM)
    if (system.get("Manufacturer") != "Dell Inc." or system.get("Model") != "PowerEdge XE9780"
            or MANAGER not in common.member_ids({"Members": (system.get("Links") or {}).get("ManagedBy")})):
        raise CapUnsupported("cannot confirm XE9780 host iDRAC")
    device.redfish.use_identity_encoding()
    before = policy(device)
    registry = device.redfish.get(REGISTRY) or {}
    entries = [a for a in (registry.get("RegistryEntries") or {}).get("Attributes", [])
               if a.get("AttributeName") == KEY]
    expected = dict(zip(("0", "1", "2"), MODES.values()))
    if (len(entries) != 1 or entries[0].get("Readonly") is not False
            or entries[0].get("Hidden") is not False or entries[0].get("Type") != "Enumeration"
            or {v["ValueName"]: v["ValueDisplayName"] for v in entries[0]["Value"]} != expected):
        raise CapUnsupported("cannot confirm writable iDRAC policy enumeration")
    target = MODES[action]
    if apply and before != target:
        if policy(device) != before:
            raise TransportError("PSU policy changed concurrently")
        def confirmed():
            current = policy(device)
            if current not in (before, target):
                raise TransportError("PSU policy changed concurrently")
            return current == target

        common.patch_and_confirm(device, ATTR, {KEY: target}, confirmed, inspect_command="nodepsu NODE policy")
    return "{}: {} -> {}".format("confirmed" if apply else "preview", before, target)
