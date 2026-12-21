"""XE9780 BlueField-3 port protocol. Never change the DPU role or power."""
import re

from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.subjects import boot_nics, common
from . import activation

ROOT = "/redfish/v1/Chassis/System.Embedded.1/NetworkAdapters"
KEY = "NetworkLinkType"
TARGETS = {"bf3-stat": None, "bf3-eth": "Ethernet", "bf3-ib": "IB"}


def ports(device):
    cards = [(path, row) for path, row in boot_nics.members(device, ROOT, required=True)
             if "BlueField-3" in str(row.get("Model"))]
    if len(cards) != 1:
        raise CapUnsupported("expected exactly one BlueField-3 adapter")
    path, card = cards[0]
    ident = card.get("Id", "")
    if not re.fullmatch(r"(NIC|InfiniBand)\.Slot\.\d+", ident) or path != ROOT + "/" + ident:
        raise CapUnsupported("unexpected BF3 adapter identity")
    base = path + "/NetworkDeviceFunctions"
    suffix = "-1" if ident.startswith("NIC.") else ""
    expected = {f"{ident}-{i}{suffix}" for i in (1, 2)}
    result = {}
    for uri, port in boot_nics.members(device, base, required=True):
        name = port.get("Id")
        if name not in expected or uri != base + "/" + name:
            raise CapUnsupported("unexpected BF3 function")
        expected.remove(name)
        attr = uri + "/Oem/Dell/DellNetworkAttributes/" + name
        active = activation.read(device, attr)
        settings = active.get("@Redfish.Settings") or {}
        dest = attr + "/Settings"
        if (settings.get("SettingsObject") or {}).get("@odata.id") != dest:
            raise TransportError("unexpected BF3 settings path for " + name)
        pending = activation.read(device, dest)
        mode = (active.get("Attributes") or {}).get(KEY)
        changes = pending.get("Attributes")
        if (mode not in ("IB", "Ethernet") or not isinstance(changes, dict)
                or (KEY in changes and changes[KEY] not in ("IB", "Ethernet"))):
            raise CapUnsupported("invalid BF3 link attributes for " + name)
        result[name] = (dest, mode, changes, settings.get("SupportedApplyTimes") or [],
                        (pending.get("@Redfish.SettingsApplyTime") or {}).get("ApplyTime"))
    if expected:
        raise CapUnsupported("incomplete BF3 port inventory")
    return result


def check_host(device):
    for key, expected in (("system_id", "System.Embedded.1"), ("chassis_id", "System.Embedded.1"),
                          ("manager_id", "iDRAC.Embedded.1")):
        if device.vars.get(key) not in (None, "", expected):
            raise CapUnsupported("BF3 requires XE9780 host and iDRAC")
    host = activation.read(device, activation.SYSTEM)
    if host.get("Model") != "PowerEdge XE9780" or host.get("Manufacturer") != "Dell Inc.":
        raise CapUnsupported("BF3 link configuration requires Dell PowerEdge XE9780")


def check_link(device, name, target):
    key = "NetworkAttributesRegistry_" + name
    uri = "/redfish/v1/Registries/" + key + "/" + key + ".json"
    data = device.redfish.get(uri) or {}
    attrs = (data.get("RegistryEntries") or {}).get("Attributes") or []
    matches = [r for r in attrs if r.get("AttributeName") == KEY]
    if len(matches) != 1:
        raise CapUnsupported("cannot verify NetworkLinkType registry for " + name)
    attr = matches[0]
    if (any(attr.get(k) is not False for k in ("ReadOnly", "Immutable", "Hidden"))
            or target not in [v.get("ValueName") for v in attr.get("Value") or []]):
        raise CapUnsupported("unsupported BF3 link change for " + name)


def run(device, action):
    target = TARGETS[action]
    if target:
        check_host(device)
    lines, writes = [], []
    for name, (path, mode, changes, times, apply) in sorted(ports(device).items()):
        lines.append(f"{name} Mode={mode} Pending={changes.get(KEY, 'None')}")
        if not target:
            continue
        if changes:
            if changes != {KEY: target} or apply != "OnReset":
                raise CapUnsupported("review pending settings before changing " + name)
            lines.append(name + " already pending on reset")
        elif mode != target:
            if "OnReset" not in times:
                raise CapUnsupported("OnReset unavailable for " + name)
            check_link(device, name, target)
            writes.append((name, path))
    if not writes:
        return lines
    activation.idle(device)
    body = {"Attributes": {KEY: target}, "@Redfish.SettingsApplyTime": {"ApplyTime": "OnReset"}}
    confirmed = []
    for name, path in writes:
        try:
            common.require_write_success(path, common.patch(device, path, body))
            row = activation.read(device, path)
            if (row.get("Attributes") != body["Attributes"] or
                    (row.get("@Redfish.SettingsApplyTime") or {}).get("ApplyTime") != "OnReset"):
                raise TransportError("OnReset readback mismatch")
        except TransportError as exc:
            raise TransportError(f"{name} unconfirmed. Confirmed ports: {confirmed}. "
                                 f"Check bf3-stat and iDRAC jobs before retry or reboot. {exc}") from exc
        confirmed.append(name)
        lines.append(f"{name} Pending={target} OnReset")
    return lines + ["Verify iDRAC jobs before a separate power cycle. Then run bf3-stat."]
