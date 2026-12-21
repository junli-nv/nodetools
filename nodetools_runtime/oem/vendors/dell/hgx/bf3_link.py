"""XE9780 BlueField-3 port protocol. Never change the DPU role or power."""
import re
import time

from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.subjects import boot_nics, common
from . import activation

ROOT = "/redfish/v1/Chassis/System.Embedded.1/NetworkAdapters"
KEY = "NetworkLinkType"
TARGETS = {"bf3-stat": None, "bf3-eth": "Ethernet", "bf3-ib": "IB"}


def valid_id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value)


def ports(device):
    cards = [(path, row) for path, row in boot_nics.members(device, ROOT, required=True)
             if re.search(r"BlueField[- ]?3\b", str(row.get("Model")), re.I)]
    if len(cards) != 1:
        raise CapUnsupported(f"found {len(cards)} BlueField-3 adapters, expected one")
    path, card = cards[0]
    ident = card.get("Id")
    if not valid_id(ident) or path != ROOT + "/" + ident:
        raise CapUnsupported("unexpected BF3 adapter identity")
    physical = {}
    for uri, row in boot_nics.members(device, path + "/Ports", required=True):
        key = row.get("Id")
        if not valid_id(key) or uri != path + "/Ports/" + key or key in physical:
            raise CapUnsupported("ambiguous BF3 physical port")
        physical[key] = (row.get("Status") or {}).get("State", "Unknown")
    base = path + "/NetworkDeviceFunctions"
    result, mapped = {}, set()
    functions = list(boot_nics.members(device, base, required=False))
    for uri, port in functions:
        name = port.get("Id")
        if not valid_id(name) or uri != base + "/" + name or name in result:
            raise CapUnsupported("unexpected BF3 function")
        links = port.get("Links") or {}
        assignments = set()
        for ref in (links.get("PhysicalNetworkPortAssignment"), links.get("PhysicalPortAssignment"),
                    port.get("PhysicalPortAssignment")):
            if not ref:
                continue
            dest = ref.get("@odata.id", "")
            key = dest.rsplit("/", 1)[-1]
            if key not in physical or dest not in (path + "/Ports/" + key, path + "/NetworkPorts/" + key):
                raise CapUnsupported("unverified physical port for " + name)
            assignments.add(key)
        if not assignments:
            assignments = {k for k in physical if name in (k, k + "-1")}
        if len(assignments) != 1 or mapped & assignments:
            raise CapUnsupported("ambiguous BF3 port mapping for " + name)
        mapped.update(assignments)
        attr = uri + "/Oem/Dell/DellNetworkAttributes/" + name
        dell = (links.get("Oem") or {}).get("Dell") or {}
        advertised = dell.get("DellNetworkAttributes")
        if advertised and advertised.get("@odata.id") != attr:
            raise CapUnsupported("unexpected attributes link for " + name)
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
    for key in physical.keys() - mapped:
        if key in result:
            raise CapUnsupported("ambiguous port and function identity " + key)
        legacy = path + "/NetworkPorts/" + key
        view = device.redfish.get(legacy) or {}
        state = physical[key]
        if isinstance(view, dict) and view.get("@odata.id") == legacy:
            state += " NetworkPorts.State=" + str((view.get("Status") or {}).get("State", "Unknown"))
        result[key] = (None, "Unknown", {}, [], state)
    if not physical or len(physical) > 2:
        raise CapUnsupported(f"{ident}: found {len(physical)} physical ports, expected two")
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


def inventory(device):
    rows = ports(device)
    if len(rows) < 2 or any(row[0] is None for row in rows.values()):
        time.sleep(2)
        rows = ports(device)
    return rows


def review(device, lines, incomplete, staged):
    if not (incomplete or staged):
        return
    if incomplete:
        lines.append("WARNING: BF3 incomplete. Mode=Unknown for missing ports. Wait for inventory refresh and repeat "
                     f"./nodebios {device.name} bf3-stat. If still missing after a normal "
                     "cycle, consider reseat only during maintenance with the host off.")
    try:
        activation.idle(device)
    except (CapUnsupported, TransportError) as exc:
        lines.append(f"WARNING: Hold reboot. {exc}. Check ./nodebios {device.name} jobs")
    else:
        if staged and not incomplete:
            lines.append("Pending only. Verify job results before a separate power cycle. "
                         f"After boot run ./nodebios {device.name} bf3-stat.")


def run(device, action):
    target = TARGETS[action]
    if target:
        check_host(device)
    lines, writes = [], []
    ready = pending = 0
    rows = inventory(device)
    skipped = 2 - len(rows)
    if skipped:
        lines.append("WARNING: Only one physical BF3 port reported. Missing port skipped.")
    for name, (path, mode, changes, times, apply) in sorted(rows.items()):
        if path is None:
            reason = f"{name} Ports.State={apply} Mode=Unknown NetworkDeviceFunction unavailable"
            skipped += 1
            if target:
                reason = "WARNING: " + reason + ", skipped"
            lines.append(reason)
            continue
        if not target:
            pending += int(bool(changes))
            lines.append(f"{name} Mode={mode} Pending={changes.get(KEY, 'None')}")
            continue
        if changes:
            if changes != {KEY: target} or apply != "OnReset":
                raise CapUnsupported("review pending settings before changing " + name)
            pending += 1
            lines.append(f"{name} Mode={mode} Pending={target} OnReset (unchanged)")
        elif mode != target:
            if "OnReset" not in times:
                raise CapUnsupported("OnReset unavailable for " + name)
            check_link(device, name, target)
            writes.append((name, path))
        else:
            ready += 1
            lines.append(f"{name} Mode={mode} (unchanged)")
    if not target:
        review(device, lines, skipped, pending)
        return lines
    if not (ready or pending or writes):
        raise CapUnsupported("No configurable BF3 ports. " + " | ".join(lines))
    summary = f"Result: {ready} ready, {pending + len(writes)} pending, {skipped} skipped"
    if not writes:
        review(device, lines, skipped, pending)
        return lines + [summary]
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
    review(device, lines, skipped, True)
    return lines + [summary]
