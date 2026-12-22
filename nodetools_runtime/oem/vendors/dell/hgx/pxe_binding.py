"""Dell XE9780 IPv4 preference. Stage bindings or order, never both."""
import re
from itertools import combinations
import shlex

from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.subjects import common, netboot
from . import activation as jobs
from .bios import BIOS, order_error, pending_error

SETTINGS = BIOS + "/Settings"


def state(device, *, with_ports=True):
    host = jobs.check_host(device)
    order, staged = jobs.orders(device, host)
    active = jobs.read(device, BIOS)
    pending = jobs.read(device, SETTINGS)
    timing = (pending.get("@Redfish.SettingsApplyTime") or {}).get("ApplyTime")
    if timing != "Deferred":
        node = shlex.quote(device.name)
        raise CapUnsupported(f"expected deferred BIOS settings, ApplyTime={timing or '<missing>'}. "
                             f"Check ./nodebios {node} pending and ./nodebios {node} jobs")
    registry = device.redfish.get(BIOS + "/BiosRegistry") or {}
    link = (active.get("@Redfish.Settings") or {}).get("SettingsObject") or {}
    if (link.get("@odata.id") != SETTINGS or not registry.get("Id")
            or any(r.get("AttributeRegistry") != registry["Id"] for r in (active, pending))):
        raise CapUnsupported("unexpected BIOS settings or registry")
    attrs = active.get("Attributes") or {}
    entries = registry.get("RegistryEntries", {}).get("Attributes", [])
    ports = inventory(device) if with_ports else None
    return order, staged, attrs, pending.get("Attributes"), entries, ports


def inventory(device):
    path = jobs.SYSTEM + "/EthernetInterfaces?$expand=*($levels=1)"
    page = common.resource(device, path, required=True)
    rows = page.get("Members")
    if (not isinstance(rows, list) or len(rows) != page.get("Members@odata.count")
            or page.get("Members@odata.nextLink") or page.get("@odata.nextLink")):
        raise TransportError("incomplete EthernetInterfaces")
    if not 1 <= len(rows) <= 4:
        raise CapUnsupported("expected one to four XE9780 Ethernet interfaces")
    ports = {}
    for row in rows:
        key = row.get("Id", "")
        mac = netboot.nics.mac(row.get("MACAddress") or "")
        if not re.fullmatch(r"NIC\.Slot\.[1-9]\d*-[12]-1", key) or key in ports or (not mac and row.get("MACAddress")):
            raise CapUnsupported("unverified Ethernet port " + key)
        ports[key] = (mac, row.get("UefiDevicePath") or "")
    device.odm._validate_ports(device, jobs.SYSTEM, rows)
    macs = [mac for mac, _ in ports.values() if mac]
    if len(set(macs)) != len(macs):
        raise CapUnsupported("duplicate Ethernet MAC")
    return ports


def position(key):
    return tuple(map(int, key.split(".")[-1].split("-")[:2]))


def select(ports, filters, adapters):
    selected = []
    for key in sorted(ports, key=position):
        mac, path = ports[key]
        if not mac:
            continue
        slot, port = position(key)
        fields = dict(adapters.get(mac, {}), slot=str(slot), port=str(port))
        if filters and netboot.Entry(key, key, path, mac, "ipv4", fields).matches(filters, "ipv4"):
            selected.append(key)
    if not selected:
        raise CapUnsupported("no matching physical Ethernet ports; inspect nodemacs NODE")
    return selected


def partial(ports):
    return len(ports) < 4 or any(not mac for mac, _ in ports.values())


def selected_bindings(prefixes, current, selected):
    """Reuse existing assignments, then consume duplicate or unassigned slots first."""
    free = [i for i, key in enumerate(current) if key not in selected]
    free.sort(key=lambda i: bool(current[i]) and current.count(current[i]) == 1)
    for key in selected:
        if current.count(key) > 1:
            raise CapUnsupported("duplicate existing binding for " + key)
        if key not in current and not free:
            raise CapUnsupported("no available binding for " + key)
        index = current.index(key) if key in current else free.pop(0)
        yield prefixes[index], key


def binding(attrs, entries, ports, selected):
    if attrs.get("BootMode") != "Uefi" or str(attrs.get("NumberOfPxeDevices")) != "4":
        raise CapUnsupported("requires UEFI and four configured PXE devices")
    preferred = selected + sorted(set(ports) - set(selected), key=position)
    desired = {}
    for kind in ("Pxe", "Http"):
        prefixes = [f"{kind}Dev{i}" for i in range(1, 5)]
        current = [attrs.get(k+"Interface") for k in prefixes]
        mapping = current if set(current) == set(ports) else preferred
        pairs = (selected_bindings(prefixes, current, selected) if partial(ports)
                 else zip(prefixes, mapping))
        for prefix, key in pairs:
            if not ports[key][0]:
                raise CapUnsupported("missing MAC for " + key)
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
    if pending and order != staged:
        raise order_error(device, order, staged, order)
    if pending and partial(ports):
        usable = sorted((k for k, v in ports.items() if v[0]), key=position)
        for count in range(1, len(usable) + 1):
            for subset in combinations(usable, count):
                try:
                    expected = binding(attrs, entries, ports, list(subset))
                except CapUnsupported:
                    continue
                if expected == pending:
                    return order, staged, pending
        raise pending_error(device, attrs, pending)
    if pending:
        merged = {**attrs, **pending}
        selected = [merged.get(f"{kind}Dev{i}Interface") for kind in ("Pxe", "Http")
                    if any(f"{kind}Dev{j}Interface" in pending for j in range(1, 5))
                    for i in range(1, 5)]
        selected = selected[:4] or sorted(ports, key=position)
        if (set(selected) != set(ports)
                or binding(attrs, entries, ports, selected) != pending):
            raise pending_error(device, attrs, pending)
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


def scheduled(device, matches):
    active = [r for r in jobs.queue(device) if not jobs.ended(r)]
    if not active:
        return None
    if matches and len(active) == 1:
        row = active[0]
        jid = row["Id"]
        if jobs.scheduled_ok(row, jid) and re.fullmatch(r"JID_\d+", jid):
            detail = jobs.read(device, jobs.JOBS + "/" + jid)
            if jobs.scheduled_ok(detail, jid):
                return jid
            raise CapUnsupported(
                f"active or conflicting iDRAC jobs: {jid} ({jobs.job_state(detail)}, status={detail.get('JobStatus', 'unknown')}). "
                f"Check ./nodetask {shlex.quote(device.name)} {jid}"
            )
    ids = ", ".join(f"{r['Id']} ({jobs.job_state(r)})" for r in active)
    raise CapUnsupported(f"active or conflicting iDRAC jobs: {ids}. Check ./nodebios {device.name} jobs")


def next_steps(device, filters, job):
    node = shlex.quote(device.name)
    selector = " ".join("--" + k.replace("_", "-") + " " + shlex.quote(str(v))
                        for k, v in filters.items())
    return [job, f"Reboot required. After draining workloads: ./nodepower {node} cycle --backend redfish",
            f"After boot: ./nodenetboot {node} prefer {selector} --dry-run"]


class Preference(netboot.Plan):
    _submitted = False
    _finished = False
    _result = None

    def describe(self, device, order=None, message=None):
        return netboot.label(device, self._result or self.notes)

    def finish(self, device):
        """Only the execution pass may schedule, after an exact settings readback."""
        if self._finished or not self.needs_job:
            return
        options = device.options
        if (options.netboot_dry_run or not options.netboot_count
                or (getattr(options, "netboot_plans", None) or {}).get(device.name) is not self):
            raise CapUnsupported("not an approved prefer execution")
        self._finished = True
        if self.target == SETTINGS:
            expected = (self.current, self.current, self.after)
        else:
            expected = (self.current, self.after["BootOrder"], {})
        if for_job(device) != expected:
            raise TransportError("pending settings changed. No BIOS job submitted")
        jid = scheduled(device, True)
        if self.existing and jid != self.existing:
            raise TransportError("scheduled job changed. Check nodebios jobs before retrying")
        if jid:
            status = f"BIOS job {jid} already Scheduled. No duplicate job created."
        else:
            status = "BIOS job " + jobs.create_job(device)
        self._result = [line for line in self.notes if line.startswith("WARNING:")] + next_steps(device, options.netboot_filters, status)

    def read_order(self, device):
        jobs.verify_plan(device, self)
        if self._submitted:
            row = jobs.read(device, self.target)
            actual = (row.get("Attributes") if self.target == SETTINGS else
                      {"BootOrder": (row.get("Boot") or {}).get("BootOrder")})
            if actual == self.after:
                self.finish(device)
            return actual
        if device.options.netboot_dry_run or not device.options.netboot_count:
            raise CapUnsupported("requires approved write")
        device.redfish.use_identity_encoding()
        fresh = netboot.collect(device, "prefer", device.options)
        if fresh != self:
            raise TransportError("network boot state changed after preflight")
        if self.before == self.after:
            self.finish(device)
        elif self.target == jobs.SETTINGS and not device.redfish._etags.get(device.redfish.url(self.target)):
            raise TransportError("missing BootOrder ETag")
        return fresh.before

    def request(self):
        if self._submitted or self._finished:
            raise TransportError("re-run prefer to review pending settings before retrying")
        self._submitted = True
        if self.target == SETTINGS:
            return {"Attributes": self.after}, None
        return jobs.BootPlan.request(self)


def plan(device, filters, adapters, preview):
    if not preview and not device.options.netboot_count:
        raise CapUnsupported("XE9780 writes require explicit targets")
    order, staged, attrs, pending, entries, ports = state(device)
    selected = select(ports, filters, adapters)
    changes = binding(attrs, entries, ports, selected)
    labels = [kind+" "+port for kind in ("PXE", "HTTP") for port in selected]
    lines = ["Target: " + " -> ".join(labels) + " -> remaining entries in current order",
             "Current: " + " -> ".join(order)]
    lines.extend(f"WARNING: {key} missing MAC, skipped" for key in sorted(ports) if not ports[key][0])
    if pending != {} and (not changes or pending != changes):
        raise pending_error(device, attrs, pending, changes, exact=True)
    if changes:
        if order != staged:
            raise order_error(device, order, staged, order)
        if not pending:
            lines.extend(f"{k}: {attrs[k]} -> {v}" for k, v in changes.items())
        lines.append("PXE/HTTP bindings first. Verify BootOrder after reboot.")
        result = Preference(SETTINGS, jobs.SYSTEM, pending, changes, ports, set(selected), notes=lines)
        needs_job = True
    else:
        items = netboot.boot_items(device, jobs.SYSTEM, jobs.check_host(device), required=True)
        after = prioritize(items, order, attrs, ports, selected)
        if staged not in (order, after):
            raise order_error(device, order, staged, after)
        lines.append("Proposed: " + " -> ".join(after))
        result = Preference(jobs.SETTINGS, jobs.SYSTEM, {"BootOrder": staged}, {"BootOrder": after},
                            ports, set(selected), notes=lines)
        needs_job = order != after
    result.current = order.copy()
    result.needs_job = needs_job
    result.existing = scheduled(device, needs_job and result.before == result.after)
    if result.existing:
        lines.extend(next_steps(device, filters, f"BIOS job {result.existing} already Scheduled."))
    elif needs_job:
        lines.append("Schedule BIOS job only" if result.before == result.after else
                     "Stage settings and schedule BIOS job")
        lines.append("Manual reboot required after scheduling")
    else:
        lines.append("No changes required")
    return lines + ["Preview only"] if preview else jobs.bind_plan(device, result)

def status(device):
    jobs.check_host(device)
    attrs = jobs.read(device, BIOS).get("Attributes")
    pending = jobs.read(device, SETTINGS).get("Attributes")
    if not isinstance(attrs, dict) or not isinstance(pending, dict):
        raise TransportError("missing BIOS attributes")
    lines = [f"BootMode={attrs.get('BootMode')} NumberOfPxeDevices={attrs.get('NumberOfPxeDevices')}"]
    for kind in ("Pxe", "Http"):
        for i in range(1, 5):
            prefix = f"{kind}Dev{i}"
            enabled, port = prefix + "EnDis", prefix + "Interface"
            line = f"{prefix} {attrs.get(enabled, 'Unknown')} {attrs.get(port, 'Unknown')}"
            if enabled in pending or port in pending:
                line += f" Pending={pending.get(enabled, attrs.get(enabled))} {pending.get(port, attrs.get(port))}"
            lines.append(line)
    if pending:
        lines.append(f"Review all pending settings: ./nodebios {shlex.quote(device.name)} pending")
    return lines


SWITCHES = tuple(f"{kind}Dev{i}EnDis" for kind in ("Pxe", "Http") for i in range(1, 5))


def enable_changes(attrs, entries):
    if attrs.get("BootMode") != "Uefi" or str(attrs.get("NumberOfPxeDevices")) != "4":
        raise CapUnsupported("requires UEFI and four configured PXE devices")
    changes = {}
    for key in SWITCHES:
        if attrs.get(key) == "Enabled":
            continue
        rows = [r for r in entries if r.get("AttributeName") == key]
        row = rows[0] if len(rows) == 1 else {}
        if (attrs.get(key) != "Disabled" or row.get("Type") != "Enumeration"
                or row.get("Hidden") is not False or row.get("ReadOnly") is not False
                or row.get("Immutable") or "Enabled" not in
                [v.get("ValueName") for v in row.get("Value") or []]):
            raise CapUnsupported("cannot enable " + key)
        changes[key] = "Enabled"
    return changes


def switch_error(device, attrs, pending, changes):
    targets = changes.copy()
    if isinstance(pending, dict):
        for key in pending:
            if key in SWITCHES and pending[key] != "Enabled":
                targets[key] = "Enabled"
    return pending_error(device, attrs, pending, targets, exact=True)


def enabled_snapshot(device):
    order, staged, attrs, pending, entries, _ = state(device, with_ports=False)
    if order != staged:
        raise order_error(device, order, staged, order)
    changes = enable_changes(attrs, entries)
    if pending != changes:
        raise switch_error(device, attrs, pending, changes)
    return order, staged, pending


def initialize(device):
    """Enable network boot devices without changing interface assignments."""
    device.redfish.use_identity_encoding()
    original = state(device, with_ports=False)
    order, staged, attrs, pending, entries, _ = original
    if order != staged:
        raise order_error(device, order, staged, order)
    changes = enable_changes(attrs, entries)
    if pending != {} and pending != changes:
        raise switch_error(device, attrs, pending, changes)
    if not changes:
        return ["PXE/HTTP already initialized. No changes required."]
    existing = scheduled(device, pending == changes)
    if not pending:
        fresh = state(device, with_ports=False)
        if fresh[:4] != original[:4] or enable_changes(fresh[2], fresh[4]) != changes:
            raise TransportError("network boot state changed during preflight")
        jobs.idle(device)
        common.require_write_success(SETTINGS, common.patch(device, SETTINGS, {"Attributes": changes}))
    if enabled_snapshot(device) != (order, order, changes):
        raise TransportError("pending switches not confirmed. No job submitted. Inspect nodebios pending")
    jid = scheduled(device, True)
    if existing and existing != jid:
        raise TransportError("scheduled job changed. Inspect nodebios jobs")
    result = f"BIOS job {jid} already Scheduled" if jid else jobs.create_job(device)
    node = shlex.quote(device.name)
    return [result, "Interfaces and BootOrder unchanged. No reboot requested.",
            f"After draining workloads: ./nodepower {node} cycle --backend redfish",
            f"After boot: ./nodebios {node} netboot-stat"]
