"""Dell XE9780 IPv4 preference. Stage bindings or order, never both."""
import re
import shlex

from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.subjects import common, netboot
from . import activation as jobs
from .bios import BIOS

SETTINGS = BIOS + "/Settings"


def host_info(device):
    for key in ("system_id", "chassis_id", "manager_id"):
        expected = jobs.MANAGER if key == "manager_id" else jobs.SYSTEM
        if device.vars.get(key) not in (None, "", expected.split("/")[-1]):
            raise CapUnsupported("requires XE9780 host and iDRAC")
    host = jobs.read(device, jobs.SYSTEM)
    version = host.get("BiosVersion"), jobs.read(device, jobs.MANAGER).get("FirmwareVersion")
    if (host.get("Manufacturer") != "Dell Inc." or host.get("Model") != "PowerEdge XE9780"
            or version != ("1.10.5", "1.30.65.51")):
        raise CapUnsupported("PXE/HTTP binding requires XE9780 BIOS 1.10.5 and iDRAC 1.30.65.51")
    return host


def state(device):
    host = host_info(device)
    order, staged = jobs.orders(device, host)
    active = jobs.read(device, BIOS)
    pending = jobs.read(device, SETTINGS)
    if (pending.get("@Redfish.SettingsApplyTime") or {}).get("ApplyTime") != "Deferred":
        raise CapUnsupported("expected deferred BIOS settings")
    registry = device.redfish.get(BIOS + "/BiosRegistry") or {}
    link = (active.get("@Redfish.Settings") or {}).get("SettingsObject") or {}
    if (link.get("@odata.id") != SETTINGS or not registry.get("Id")
            or any(r.get("AttributeRegistry") != registry["Id"] for r in (active, pending))):
        raise CapUnsupported("unexpected BIOS settings or registry")
    attrs = active.get("Attributes") or {}
    entries = registry.get("RegistryEntries", {}).get("Attributes", [])
    ports = inventory(device)
    return order, staged, attrs, pending.get("Attributes"), entries, ports


def inventory(device):
    path = jobs.SYSTEM + "/EthernetInterfaces?$expand=*($levels=1)"
    page = common.resource(device, path, required=True)
    rows = page.get("Members")
    if (not isinstance(rows, list) or len(rows) != page.get("Members@odata.count")
            or page.get("Members@odata.nextLink") or page.get("@odata.nextLink")):
        raise TransportError("incomplete EthernetInterfaces")
    if len(rows) != 4:
        raise CapUnsupported(f"{len(rows)} interfaces; this profile requires four PXE/HTTP ports")
    ports = {}
    for row in rows:
        key = row.get("Id", "")
        mac = netboot.nics.mac(row.get("MACAddress") or "")
        if not re.fullmatch(r"NIC\.Slot\.[1-9]\d*-[12]-1", key) or not mac or key in ports:
            raise CapUnsupported("unverified Ethernet port " + key)
        ports[key] = (mac, row.get("UefiDevicePath") or "")
    device.odm._validate_ports(device, jobs.SYSTEM, rows)
    if len({v[0] for v in ports.values()}) != len(ports):
        raise CapUnsupported("duplicate Ethernet MAC")
    return ports


def position(key):
    return tuple(map(int, key.split(".")[-1].split("-")[:2]))


def select(ports, filters, adapters):
    selected = []
    for key in sorted(ports, key=position):
        mac, path = ports[key]
        slot, port = position(key)
        fields = dict(adapters.get(mac, {}), slot=str(slot), port=str(port))
        if filters and netboot.Entry(key, key, path, mac, "ipv4", fields).matches(filters, "ipv4"):
            selected.append(key)
    if not selected:
        raise CapUnsupported("no matching physical Ethernet ports; inspect nodemacs NODE")
    return selected


def binding(attrs, entries, ports, selected):
    if attrs.get("BootMode") != "Uefi" or str(attrs.get("NumberOfPxeDevices")) != "4":
        raise CapUnsupported("requires UEFI and four configured PXE devices")
    preferred = selected + sorted(set(ports) - set(selected), key=position)
    desired = {}
    for kind in ("Pxe", "Http"):
        prefixes = [f"{kind}Dev{i}" for i in range(1, 5)]
        current = [attrs.get(k+"Interface") for k in prefixes]
        mapping = current if set(current) == set(ports) else preferred
        for prefix, key in zip(prefixes, mapping):
            if (attrs.get("Slot"+str(position(key)[0])) != "Enabled"
                    or attrs.get(prefix+"VlanEnDis") != "Disabled"
                    or attrs.get(prefix+"Protocol") != "IPv4"):
                raise CapUnsupported(f"verify slot, IPv4 and untagged VLAN for {prefix}")
            desired[prefix+"Interface"] = key
            desired[prefix+"EnDis"] = "Enabled"
    for key, target in desired.items():
        rows = [e for e in entries if e.get("AttributeName") == key]
        row = rows[0] if len(rows) == 1 else {}
        allowed = [v.get("ValueName") for v in row.get("Value", [])]
        if (row.get("Type") != "Enumeration" or row.get("Hidden") is not False
                or row.get("ReadOnly") is not False or target not in allowed or attrs.get(key) not in allowed):
            raise CapUnsupported("unverified BIOS setting " + key)
    return {k: v for k, v in desired.items() if attrs[k] != v}


def for_job(device):
    order, staged, attrs, pending, entries, ports = state(device)
    if not isinstance(pending, dict):
        raise TransportError("missing pending attributes")
    if pending:
        merged = {**attrs, **pending}
        selected = [merged.get(f"{kind}Dev{i}Interface") for kind in ("Pxe", "Http")
                    if any(f"{kind}Dev{j}Interface" in pending for j in range(1, 5))
                    for i in range(1, 5)]
        selected = selected[:4] or sorted(ports, key=position)
        if (order != staged or set(selected) != set(ports)
                or binding(attrs, entries, ports, selected) != pending):
            raise CapUnsupported("unexpected pending changes; inspect nodebios NODE pending")
    return order, staged, pending


def prioritize(items, order, attrs, ports, selected):
    found = {}
    for _, item in items:
        key = item.get("BootOptionReference") or item.get("Id")
        name = item.get("DisplayName") or ""
        match = re.search(r"\b(PXE|HTTP)\s+Device\s+([1-4])\b", name, re.I)
        if not match or key not in order or item.get("BootOptionEnabled") is False:
            continue
        kind = match[1].title()
        port = attrs.get(f"{kind}Dev{match[2]}Interface")
        if port not in selected:
            continue
        mac = netboot.address(name, item.get("UefiDevicePath") or "")
        if (mac != ports[port][0] or (kind, port) in found or "ipv6" in name.lower()):
            raise CapUnsupported("ambiguous or inconsistent network boot option " + key)
        found[kind, port] = key
    keys = [found.get((kind, port)) for kind in ("Pxe", "Http") for port in selected]
    if None in keys or len(set(keys)) != len(keys):
        raise CapUnsupported("missing or ambiguous PXE/HTTP BootOptions; verify BIOS job and reboot")
    return keys + [k for k in order if k not in keys]


def next_steps(device, filters, order=None):
    node = shlex.quote(device.name)
    bios = f"./nodebios {node}"
    net = f"./nodenetboot {node}"
    selector = " ".join("--" + k.replace("_", "-") + " " + shlex.quote(str(v))
                        for k, v in filters.items())
    confirm = " --boot-order " + shlex.quote(",".join(order)) if order else ""
    subject = "BootOrder" if order else "PXE/HTTP bindings"
    return [
        f"{subject} staged and verified, not active. nodebootorder still shows the active order.",
        "No job created or reboot requested by this command.",
        f"1. Check pending BIOS attributes: {bios} pending",
        f"2. Preview the job and verify all changes: {bios} apply --dry-run",
        f"3. Only if correct, schedule the BIOS job: {bios} apply{confirm}",
        f"4. Check the returned job ID: {bios} jobs",
        "5. Wait for Scheduled. Stop on errors. Drain workloads and confirm downtime before power cycling:",
        f"   ./nodepower {node} cycle",
        f"6. After boot, verify the job completed successfully: {bios} jobs",
        f"7. Check active boot order: ./nodebootorder {node}",
        f"8. Check PXE entries: {net} list",
        f"9. Verify preference: {net} prefer {selector} --dry-run",
        "If a change is still needed, review it before repeating prefer without --dry-run.",
    ]


class Preference(netboot.Plan):
    def describe(self, device, order=None, message=None):
        return netboot.label(device, self.notes)

    def apply_preference(self, device):
        if device.options.netboot_dry_run or device.options.netboot_count != 1:
            raise CapUnsupported("requires single-node write")
        device.redfish.use_identity_encoding()
        fresh = netboot.collect(device, "prefer", device.options)
        if fresh != self:
            raise TransportError("network boot state changed after preflight")
        if self.before == self.after:
            return self.describe(device)
        if self.target == SETTINGS:
            common.patch_and_confirm(device, SETTINGS, self.after,
                                     lambda: jobs.read(device, SETTINGS).get("Attributes") == self.after,
                                     inspect_command="nodebios NODE pending")
            return netboot.label(device, next_steps(device, device.options.netboot_filters))
        if not device.redfish._etags.get(device.redfish.url(jobs.SETTINGS)):
            raise TransportError("missing BootOrder ETag")
        boot = jobs.BootPlan(jobs.SETTINGS, jobs.SYSTEM, self.before, self.after, {}, set())
        payload, source = boot.request()
        response = common.patch(device, jobs.SETTINGS, payload, etag_source=source)
        common.require_write_success(jobs.SETTINGS, response)
        if jobs.read(device, jobs.SETTINGS).get("Boot", {}).get("BootOrder") != self.after["BootOrder"]:
            raise TransportError("BootOrder readback mismatch; inspect settings before retrying")
        return netboot.label(device, next_steps(device, device.options.netboot_filters, self.after["BootOrder"]))


def plan(device, filters, adapters, preview):
    if not preview and device.options.netboot_count != 1:
        raise CapUnsupported("XE9780 writes require one node")
    order, staged, attrs, pending, entries, ports = state(device)
    selected = select(ports, filters, adapters)
    changes = binding(attrs, entries, ports, selected)
    labels = [kind+" "+port for kind in ("PXE", "HTTP") for port in selected]
    lines = ["Target: " + " -> ".join(labels) + " -> remaining entries in current order",
             "Current: " + " -> ".join(order)]
    if pending != {} and (not changes or pending != changes):
        raise CapUnsupported("conflicting BIOS settings; inspect nodebios NODE pending")
    jobs.idle(device)
    if changes:
        if order != staged:
            raise CapUnsupported("conflicting pending BootOrder")
        lines.extend(f"{k}: {attrs[k]} -> {v}" for k, v in changes.items())
        lines.append("BootOrder deferred until BIOS activation and reboot. Repeat prefer afterwards.")
        if pending:
            lines.extend(next_steps(device, filters))
        result = Preference(SETTINGS, jobs.SYSTEM, pending, changes, ports, set(selected), notes=lines)
    else:
        items = netboot.boot_items(device, jobs.SYSTEM, host_info(device), required=True)
        after = prioritize(items, order, attrs, ports, selected)
        if staged not in (order, after):
            raise CapUnsupported("conflicting pending BootOrder")
        lines.append("Proposed: " + " -> ".join(after))
        if staged == after:
            lines.extend(["No changes required"] if order == after else next_steps(device, filters, after))
        result = Preference(jobs.SETTINGS, jobs.SYSTEM, {"BootOrder": staged}, {"BootOrder": after},
                            ports, set(selected), notes=lines)
    return lines + ["Preview only"] if preview else result
