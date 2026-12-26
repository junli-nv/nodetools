"""PowerEdge XE9780 Redfish reads. HGX resources are optional."""
import re
from collections import Counter

from .. import BIOS, PROFILE, Dell
from .. import activation, bios as preset, diagnostics, power_policy

SYSTEM = "/redfish/v1/Systems/System.Embedded.1"
BASE = "/redfish/v1/Chassis/System.Embedded.1/"
INLET = BASE + "Sensors/InletTemp"
POWER = BASE + "Sensors/SystemBoardPwrConsumption"
FANS = BASE + "ThermalSubsystem/Fans?$expand=*($levels=1)"
GPU = "/redfish/v1/Chassis/HGX_Chassis_0/Sensors/HGX_Chassis_0_TotalGPU_Power_0"


def identity_member(members):
    manager = "/redfish/v1/Managers/iDRAC.Embedded.1"
    if manager in members:
        return manager
    if members[0] == "/redfish/v1/Systems/HGX_Baseboard_0" and SYSTEM in members:
        return SYSTEM
    return members[0]


def direct_identity(redfish):
    host = redfish.get("/redfish/v1/Systems/System.Embedded.1") or {}
    if not (host.get("Model") == "PowerEdge XE9780" and host.get("Manufacturer") and host.get("BiosVersion")):
        return None
    mgr = redfish.get("/redfish/v1/Managers/iDRAC.Embedded.1") or {}
    if mgr.get("FirmwareVersion"):
        return dict(bmc_fw=mgr["FirmwareVersion"], manufacturer=host["Manufacturer"],
                    model=host["Model"], bios=host["BiosVersion"])


def ssh_console(host, user, port, address):
    v = host.vars
    if (address == host.address and port == 22 and user and user == v.get("bmc_username")
            and v.get("bmc_password")):
        return "console com2", v["bmc_password"]


def host_manager_candidate(controllers):
    base = "/redfish/v1/Managers/"
    if set(controllers) != {base + "iDRAC.Embedded.1", base + "HGX_BMC_0"}:
        return False
    links = controllers[base + "iDRAC.Embedded.1"].get("Links") or {}
    servers = links.get("ManagerForServers")
    return (isinstance(servers, list) and len(servers) == 1 and isinstance(servers[0], dict)
            and servers[0].get("@odata.id") == SYSTEM)


def host_pair(systems):
    if set(systems) == {"/redfish/v1/Systems/HGX_Baseboard_0", "/redfish/v1/Systems/System.Embedded.1"}:
        host = systems["/redfish/v1/Systems/System.Embedded.1"]
        if host.get("Model") == "PowerEdge XE9780":
            return host


def matches(v):
    return (str(v.get("system_model", "")).strip().upper() == "POWEREDGE XE9780"
            and all(not v.get(k) or v[k] == "System.Embedded.1"
                    for k in ("system_id", "chassis_id", "temp_chassis_id"))
            and v.get("oem", "dell").lower() == "dell")


def summary(fetch, value, index):
    def sensor(path, units, kind):
        row = fetch(path)
        if row.get("Id") == path.rsplit("/", 1)[1]:
            return value(row, units, kind)

    inlet = sensor(INLET, "Cel", "Temperature")
    power = sensor(POWER, "W", "Power")
    gpu = sensor(GPU, "W", "Power")
    data = fetch(FANS)
    rows = index(data.get("Members"))
    speeds = []
    for n in range(1, 21):
        row = rows.get(f"Fan{n}") or {}
        speed = row.get("SpeedPercent") or {}
        if speed.get("DataSourceUri") != BASE + f"Sensors/Fan{n}_1":
            break
        speeds.append(value({"Reading": speed.get("SpeedRPM"), "Status": row.get("Status"),
                             "ReadingUnits": "RPM"}, "RPM"))
    if (len(speeds) != 20 or None in speeds or data.get("Members@odata.nextLink")
            or data.get("Members@odata.count") != 20 or len(rows) != 20):
        speeds = []
    return inlet, power, gpu, speeds, [INLET, POWER, GPU, FANS, FANS]


MACS = SYSTEM + "/EthernetInterfaces?$expand=*($levels=1)"


def _port_mac(device, slot, port):
    """Read exact physical resources only. Never use this for boot selection."""
    from nodetools_runtime.errors import TransportError

    for collection in ("NetworkDeviceFunctions", "NetworkPorts"):
        candidates = {}
        for kind in ("NIC", "InfiniBand"):
            adapter = f"{kind}.Slot.{slot}"
            ident = f"{adapter}-{port}"
            if collection == "NetworkDeviceFunctions" and kind == "NIC":
                ident += "-1"
            uri = f"{BASE}NetworkAdapters/{adapter}/{collection}/{ident}"
            try:
                status, row = device.redfish.get_raw(uri, follow_redirects=False)
            except TransportError:
                return None
            if status == 404:
                continue
            if (status != 200 or not isinstance(row, dict) or row.get("Id") != ident
                    or row.get("@odata.id") != uri):
                return None
            if collection == "NetworkDeviceFunctions":
                eth = row.get("Ethernet") or {}
                if not isinstance(eth, dict):
                    return None
                values = [eth.get("MACAddress") or eth.get("PermanentMACAddress")]
            else:
                values = row.get("AssociatedNetworkAddresses") or []
                if not isinstance(values, list):
                    return None
            for value in values:
                if not isinstance(value, str) or not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", value):
                    continue
                if int(value[:2], 16) & 1 or value == "00:00:00:00:00:00":
                    continue
                candidates.setdefault(value.lower(), value)
        if candidates:
            return next(iter(candidates.values())) if len(candidates) == 1 else None
    return None


ADAPTERS = BASE + "NetworkAdapters?$expand=."


def _bluefield_ib_rows(device, rows):
    from nodetools_runtime.subjects import firmware
    from nodetools_runtime.transport.collections import collection_members

    seen = set()
    for row in rows:
        match = re.fullmatch(r"(?:NIC|InfiniBand)\.Slot\.(\d+)-(\d+)(?:-\d+)?", str(row.get("Id")))
        if match:
            seen.add(match.groups())
    first = device.redfish.get(ADAPTERS)
    if not first or "Members" not in first:
        return
    root = ADAPTERS.partition("?")[0]
    for card in collection_members(ADAPTERS, device.redfish.get, first=first):
        path = card.get("@odata.id", "")
        match = re.fullmatch(re.escape(root) + r"/InfiniBand\.Slot\.(\d+)", str(path))
        if not match:
            continue
        if not card.get("Model"):
            card = device.redfish.get(path) or {}
        ident = path.rsplit("/", 1)[1]
        if (card.get("Id") != ident or card.get("@odata.id") != path
                or not re.search(r"\bBlueField(?:[- ]?\d+)?\b", str(card.get("Model")), re.I)):
            continue
        ports = path + "/NetworkPorts"
        if (card.get("NetworkPorts") or {}).get("@odata.id") != ports:
            continue
        for uri, port in firmware.collection(device, ports):
            key = str(port.get("Id"))
            number = re.fullmatch(re.escape(ident) + r"-(\d+)", key)
            if (not number or (match[1], number[1]) in seen or uri != ports + "/" + key
                    or port.get("@odata.id") != uri or port.get("ActiveLinkTechnology") != "InfiniBand"):
                continue
            values = port.get("AssociatedNetworkAddresses")
            if not isinstance(values, list):
                continue
            for value in values:
                if isinstance(value, str) and re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", value):
                    yield dict(Id=key, MACAddress=value, LinkStatus=port.get("LinkStatus"),
                               SpeedMbps=port.get("CurrentLinkSpeedMbps"))


class XE9780(Dell):
    @staticmethod
    def virtual_cd_once(device):
        """Select the mapped iDRAC optical drive without changing UEFI BootOrder."""
        from nodetools_runtime.errors import CapUnsupported, TransportError
        from nodetools_runtime.subjects import common

        host = activation.check_host(device)
        boot = host.get("Boot") or {}
        order = boot.get("BootOrder")
        if not isinstance(order, list):
            raise CapUnsupported("cannot verify current BootOrder")
        media = activation.read(device, SYSTEM + "/VirtualMedia/1")
        if (media.get("Inserted") is not True or media.get("ConnectedVia") != "URI"
                or not {"CD", "DVD"}.intersection(media.get("MediaTypes") or [])
                or not str(media.get("ImageName")).lower().endswith(".iso")):
            raise CapUnsupported("mount an ISO first and check nodevm " + device.name)
        path = power_policy.MANAGER + "/Oem/Dell/DellAttributes/iDRAC.Embedded.1"
        target = "ServerBoot.1.FirstBootDevice"
        once = "ServerBoot.1.BootOnce"
        attrs = activation.read(device, path).get("Attributes") or {}
        mode = boot.get("BootSourceOverrideEnabled")
        if (attrs.get(target), attrs.get(once), mode) != ("VCD-DVD", "Enabled", "Once"):
            if (mode != "Disabled" or attrs.get(target) != "Normal"
                    or attrs.get(once) not in ("Enabled", "Disabled")):
                raise CapUnsupported("check existing iDRAC boot override before selecting virtual CD")
            body = {"Attributes": {target: "VCD-DVD", once: "Enabled"}}
            common.require_write_success(path, common.patch(device, path, body, etag_source=path))
            attrs = activation.read(device, path).get("Attributes") or {}
            boot = activation.read(device, SYSTEM).get("Boot") or {}
        # iDRAC can return a null standard target for an OEM virtual CD override.
        if (attrs.get(target) != "VCD-DVD" or attrs.get(once) != "Enabled"
                or boot.get("BootSourceOverrideEnabled") != "Once" or boot.get("BootOrder") != order):
            raise TransportError("iDRAC virtual CD override unconfirmed. Check settings before reboot")
        return [f"{device.name}: One-time virtual CD verified via iDRAC (VCD-DVD). Reboot separately."]

    def ipmi_boot_mode(self, device):
        return "UEFI"

    def clear_task_queue(self, device, dry_run):
        return activation.clear_task_queue(self, device, dry_run)

    def cancel_task(self, device, task_id, dry_run):
        return activation.cancel_task(device, task_id, dry_run)

    def _mac_rows(self, device, path, rows):
        if path != SYSTEM or device.vars.get("chassis_id", "System.Embedded.1") != "System.Embedded.1":
            return rows
        addresses = []
        for row in rows:
            address = row.get("MACAddress")
            match = re.fullmatch(r"NIC\.Slot\.([1-9]\d*)-([12])-1", str(row.get("Id")))
            if match and address in (None, ""):
                address = _port_mac(device, *match.groups())
            addresses.append(address)
        counts = Counter(str(value).lower() for value in addresses if value)
        result = [dict(row, MACAddress=value) if not row.get("MACAddress") and value
                and counts[str(value).lower()] == 1 else row
                  for row, value in zip(rows, addresses)]
        result.extend(_bluefield_ib_rows(device, rows))
        return result

    @staticmethod
    def diagnostic_read(device, action):
        if action != "trace":
            return diagnostics.read(device, action)
        from nodetools_runtime.errors import TransportError
        path = BASE + "Sensors"
        data = device.redfish.get(path + "?$expand=*($levels=1)") or {}
        items = data.get("Members") or []
        if (not items or len(items) != data.get("Members@odata.count")
                or data.get("Members@odata.nextLink") or len({i.get("Id") for i in items}) != len(items)):
            raise TransportError("incomplete Dell sensor collection")
        lines = []
        for item in items:
            key = item.get("Id")
            if not key or item.get("@odata.id") != path + "/" + key:
                raise TransportError("unexpected Dell sensor identity")
            value = item.get("Reading")
            health = (item.get("Status") or {}).get("Health") or "NA"
            lines.append("{} {} {} {}".format(key, value if value is not None else "NA",
                                              item.get("ReadingUnits") or "", health))
        return lines

    bios_job = staticmethod(activation.job)

    @staticmethod
    def boot_override_resource(device, path, resource):
        from nodetools_runtime.errors import CapUnsupported
        if path != SYSTEM or resource.get("@odata.id") != SYSTEM:
            raise CapUnsupported("XE9780 boot override requires the host system")
        if "BootSourceOverrideTarget@Redfish.AllowableValues" in (resource.get("Boot") or {}):
            return path, resource
        link = (resource.get("@Redfish.Settings") or {}).get("SettingsObject") or {}
        if link.get("@odata.id") != activation.SETTINGS:
            raise CapUnsupported("cannot verify host boot settings link")
        return activation.SETTINGS, activation.read(device, activation.SETTINGS)
    bios_base_preset = True

    @staticmethod
    def bios_base_preview(device):
        return preset.apply(device, dry_run=True, base=True)

    bios_opt = staticmethod(preset.apply)
    product_name = "PowerEdge XE9780"

    def _reseat(self, device):
        """Request iDRAC10 Virtual AC Cycle on an already powered-off host."""
        from nodetools_runtime.errors import AuthError, CapUnsupported, TransportError, WriteRedirect
        from nodetools_runtime.subjects import common

        chassis = BASE.rstrip("/")
        manager = power_policy.MANAGER
        for field, uri in (("system_id", SYSTEM), ("chassis_id", chassis), ("manager_id", manager)):
            if device.vars.get(field) not in (None, "", uri.rsplit("/", 1)[1]):
                raise CapUnsupported("reseat requires the XE9780 host iDRAC, system and chassis")
        target = chassis + "/Actions/Oem/DellOemChassis.ExtendedReset"
        request = {"ResetType": "PowerCycle", "FinalState": "Off"}
        for uri in (chassis, SYSTEM):
            data = device.redfish.get(uri)
            if (not isinstance(data, dict) or data.get("@odata.id") != uri
                    or data.get("Manufacturer") != "Dell Inc." or data.get("Model") != self.product_name
                    or (data.get("Links") or {}).get("ManagedBy") != [{"@odata.id": manager}]):
                raise CapUnsupported("cannot confirm XE9780 host resources for reseat")
            if data.get("PowerState") != "Off":
                raise CapUnsupported("reseat requires a powered-off host (PowerState=Off)")
            if uri == SYSTEM:
                if data["Links"].get("Chassis") != [{"@odata.id": chassis}]:
                    raise CapUnsupported("system does not identify the XE9780 host chassis")
            else:
                actions = data.get("Actions") or {}
                reset = actions.get("#Chassis.Reset") or {}
                types = reset.get("ResetType@Redfish.AllowableValues") or []
                if isinstance(types, list) and "FullPowerCycle" in types:
                    target = chassis + "/Actions/Chassis.Reset"
                    if reset.get("target") != target:
                        raise CapUnsupported("unexpected Chassis.Reset target")
                    request = {"ResetType": "FullPowerCycle"}
                    continue
                action = (actions.get("Oem") or {}).get("#DellOemChassis.ExtendedReset")
                if action is None:
                    raise CapUnsupported("neither FullPowerCycle nor Dell ExtendedReset advertised. No reset requested")
                if not isinstance(action, dict) or action.get("target") != target:
                    raise CapUnsupported("unexpected Dell ExtendedReset target")
                for field, value in request.items():
                    allowed = action.get(field + "@Redfish.AllowableValues")
                    if allowed is not None and (not isinstance(allowed, list) or value not in allowed):
                        raise CapUnsupported("Dell ExtendedReset does not allow " + value)
        try:
            status, body = common.post(device, target, request)
        except (AuthError, WriteRedirect):
            raise
        except TransportError as exc:
            raise TransportError("Virtual AC Cycle outcome unknown, check iDRAC before retrying") from exc
        if status not in (200, 202, 204) or (isinstance(body, dict) and "error" in body):
            raise TransportError(f"Virtual AC Cycle request failed (HTTP {status})")
        if request["ResetType"] == "FullPowerCycle":
            return [f"{device.name}: FullPowerCycle accepted, host expected to power on, completion unverified"]
        return [f"{device.name}: Virtual AC Cycle accepted (FinalState=Off), completion unverified"]

    psu_modes = power_policy.MODES
    psu_policy = staticmethod(power_policy.read)
    psu_control = staticmethod(power_policy.control)

    @staticmethod
    def monitor_plan(variables):
        return summary if matches(variables) else None

    info_fixed_caps = ("bios", "netboot")
    inventory_fixed_caps = ("fan", "temp", "inlet", "psu", "monitor")
    inlet_sensor = ("System.Embedded.1", "InletTemp")
    monitor_preferred_chassis = "System.Embedded.1"
    fan_subsystem_count = 20
    temp_read_chassis = "System.Embedded.1"
    temp_read_ipmi = False
    psu_read_count = 12
    hardware_inventory_workers = 8
    hardware_inventory_dynamic = True

    def firmware_members(self, device, path):
        from nodetools_runtime.errors import TransportError
        from nodetools_runtime.subjects import common, firmware, inventory
        listing = common.resource(device, path, required=True)
        ids = common.member_ids(listing)
        if (not ids or len(set(ids)) != len(ids) or listing.get("Members@odata.nextLink")
                or len(ids) != listing.get("Members@odata.count")):
            raise TransportError("incomplete Dell firmware listing")
        if any(p.startswith(path + "/HGX_") for p in ids):
            rows = inventory._model_hardware(device, path, False, 12, listing=listing)
        else:
            rows = list(firmware.collection(device, path, required=True, expand=True))
        if (len(rows) != len(ids) or {p for p, _ in rows} != set(ids)
                or any(r.get("@odata.id") != p or r.get("Id") != p.split("/")[-1]
                       or not str(r.get("Version") or "").strip() for p, r in rows)):
            raise TransportError("Dell firmware member identity or version mismatch")
        return rows

    read_system_id = "System.Embedded.1"
    read_manager_id = "iDRAC.Embedded.1"

    def bluefield_status(self, device):
        from nodetools_runtime.subjects import boot_nics
        root = BASE + "NetworkAdapters"
        lines = {}
        for path, adapter in boot_nics.members(device, root, required=True):
            if "BlueField-3" not in str(adapter.get("Model")):
                continue
            ports = path + "/NetworkDeviceFunctions"
            before = len(lines)
            for uri, port in boot_nics.members(device, ports, required=True):
                slot = port.get("Id")
                if not slot or uri != ports + "/" + slot or slot in lines:
                    return super().bluefield_status(device)
                data = device.redfish.get(uri + "/Oem/Dell/DellNetworkAttributes/" + slot) or {}
                value = (data.get("Attributes") or {}).get("InternalCpuOffloadEngine")
                if value not in ("Enabled", "Disabled"):
                    return super().bluefield_status(device)
                lines[slot] = diagnostics.bluefield_line(slot, value)
            if len(lines) == before:
                return super().bluefield_status(device)
        if not lines:
            return super().bluefield_status(device)
        return self._label_lines(device, [lines[k] for k in sorted(lines)])

    def bootorder(self, device, action):
        from nodetools_runtime.errors import CapUnsupported, TransportError
        if device.vars.get("system_id") not in (None, "", self.read_system_id):
            raise CapUnsupported("XE9780 boot order requires the host system")
        path = SYSTEM + "/BootOptions"
        data = device.redfish.get(path + "?$expand=.") or {}
        rows = data.get("Members") or []
        entries = {r.get("Id"): r.get("DisplayName") for r in rows if isinstance(r, dict)}
        if (data.get("@odata.id") != path or data.get("Members@odata.nextLink") or not rows
                or len(entries) != len(rows) or len(rows) != data.get("Members@odata.count")
                or any(not r.get("Id") or r.get("BootOptionReference") != r["Id"]
                       or r.get("@odata.id") != path + "/" + r["Id"] or not r.get("DisplayName")
                       for r in rows)):
            return super().bootorder(device, action)
        order = self._boot_order(device)
        if not order or len(set(order)) != len(order) or not set(order).issubset(entries):
            raise TransportError("incomplete or duplicate UEFI boot order")
        return [self._label(device, f"{k},{entries[k]}", spaced=True) for k in order]

    def netboot_plan(self, device, path, system, fixed, options, adapters, filters, family, action, names):
        if action != "prefer":
            return None
        from nodetools_runtime.errors import CapUnsupported
        from nodetools_runtime.subjects import common, netboot

        preview = getattr(device.options, "netboot_dry_run", False)
        settings = (system.get("@Redfish.Settings") or {}).get("SettingsObject") or {}
        if path != SYSTEM or settings.get("@odata.id") != SYSTEM + "/Settings":
            raise CapUnsupported("cannot verify XE9780 host boot settings")
        boot = system.get("Boot") or {}
        order = boot.get("BootOrder")
        data = common.resource(device, SYSTEM + "/Settings", required=True)
        if data.get("@odata.id") != SYSTEM + "/Settings":
            raise CapUnsupported("unexpected boot settings resource")
        pending = data.get("Boot") or {}
        staged = pending.get("BootOrder")
        if (not isinstance(order, list) or not order or not isinstance(staged, list)
                or sorted(order) != sorted(staged) or len(set(order)) != len(order)
                or any(netboot.reference(k) not in names for k in order)):
            raise CapUnsupported("incomplete, duplicate or conflicting boot order")
        if family == "ipv4":
            from .. import pxe_binding
            bios_settings = activation.read(device, pxe_binding.SETTINGS)
            timing = bios_settings.get("@Redfish.SettingsApplyTime") or {}
            if timing.get("ApplyTime") == "Deferred":
                return pxe_binding.plan(device, filters, adapters, preview)
            if timing:
                raise CapUnsupported("unexpected BIOS apply time")
        lines = activation.prefer(device, options, filters, family, names, order, staged, preview)
        if preview and boot.get("BootSourceOverrideEnabled") in ("Once", "Continuous"):
            lines.append("Existing boot override remains active")
        return lines

    def boot_inventory(self, device, system, chassis, items):
        from nodetools_runtime.subjects import boot_nics, netboot

        targets = []
        for _, item in items:
            title, uefi = item.get("DisplayName") or "", item.get("UefiDevicePath") or ""
            if item.get("BootOptionEnabled") is False or not netboot.pxe(title, uefi):
                continue
            mac, link = netboot.address(title, uefi), self.boot_port(item)
            if not mac or not link:
                return {}
            targets.append((mac, *link))
        if not targets:
            return {}
        paths = {path for _, path, _ in targets}
        adapters = boot_nics.inventory(device, system, chassis, adapter_paths=paths)
        if any(adapters.get(mac, {}).get("port") != port for mac, _, port in targets):
            return {}
        return adapters

    @staticmethod
    def boot_port(item):
        import re
        links = item.get("RelatedItem") or []
        if not isinstance(links, list) or len(links) != 1 or not isinstance(links[0], dict):
            return None
        path = links[0].get("@odata.id") or ""
        match = re.fullmatch(r"(/redfish/v1/Chassis/System\.Embedded\.1/NetworkAdapters/"
                             r"NIC\.Slot\.(\d+))/NetworkDeviceFunctions/(NIC\.Slot\.\2-\d+)-\d+", str(path))
        return (match[1], match[3]) if match else None

    @staticmethod
    def adapter_slot(adapter):
        import re
        match = re.fullmatch(r"NIC\.Slot\.(\d+)", str(adapter.get("Id")))
        return match[1] if match else None

    def netboot(self, device, action):
        system = device.vars.get("system_id") or self.read_system_id
        data = device.redfish.get(f"/redfish/v1/Systems/{system}/Bios") or {}
        attrs = data.get("Attributes") or {}
        rows = []
        for index in range(1, 5):
            keys = (f"PxeDev{index}EnDis", f"PxeDev{index}Interface")
            if not all(attrs.get(k) for k in keys):
                return super().netboot(device, action)
            rows.append(self._label(device, "\t".join(f"{k}={attrs[k]}" for k in keys)))
        return rows

    def bios(self, device, action):
        if action == "opt-check":
            return self._label_lines(device, preset.check(device))
        if action == "base":
            return preset.apply(device, base=True)
        if action == "pending":
            from nodetools_runtime.subjects import common
            from nodetools_runtime.errors import TransportError
            system = common.system_path(device, device.vars.get("system_id") or self.read_system_id)
            data = common.resource(device, system + "/Bios/Settings", required=True)
            attrs = data.get("Attributes")
            if not isinstance(attrs, dict):
                raise TransportError("invalid pending BIOS attributes")
            return [self._label(device, f"{k}={v}") for k, v in sorted(attrs.items())
                    if "password" not in k.lower()] or [self._label(device, "No pending BIOS settings")]
        if device.vars.get("system_id", self.read_system_id) != self.read_system_id:
            from nodetools_runtime.errors import CapUnsupported
            raise CapUnsupported("XE9780 BIOS requires the host system")
        if action in ("netboot-stat", "netboot-init"):
            from .. import pxe_binding
            handler = pxe_binding.status if action == "netboot-stat" else pxe_binding.initialize
            return self._label_lines(device, handler(device))
        from .. import bf3_link
        if action in bf3_link.TARGETS:
            return self._label_lines(device, bf3_link.run(device, action))
        return super().bios(device, action)

    def _validate_ports(self, device, path, rows):
        import re
        from nodetools_runtime.errors import TransportError
        from nodetools_runtime.subjects import common
        # Two complete dual-port adapters, in any slots.
        actual = {r["Id"] for r in rows}
        slots = {m[1] for ident in actual if (m := re.fullmatch(r"NIC\.Slot\.(\d+)-[12]-1", ident))}
        expected = {f"NIC.Slot.{slot}-{port}-1" for slot in slots for port in (1, 2)}
        if len(slots) != 2 or actual != expected:
            if path != SYSTEM or device.vars.get("chassis_id", "System.Embedded.1") != "System.Embedded.1":
                raise TransportError("cannot verify physical ports for selected resources")
            def expanded(uri):
                page = common.resource(device, uri + "?$expand=.", required=True)
                items = page.get("Members")
                if (not isinstance(items, list) or len(items) != page.get("Members@odata.count")
                        or page.get("Members@odata.nextLink")):
                    raise TransportError("incomplete physical NIC inventory")
                return items
            physical = []
            for adapter in expanded(BASE + "NetworkAdapters"):
                uri = (adapter.get("Ports") or {}).get("@odata.id")
                if not uri or uri != BASE + "NetworkAdapters/" + str(adapter.get("Id")) + "/Ports":
                    raise TransportError("invalid physical port collection")
                for port in expanded(uri):
                    if port.get("LinkNetworkTechnology") == "Ethernet":
                        physical.append(str(port.get("Id")) + "-1")
            if len(physical) != len(rows) or set(physical) != actual:
                raise TransportError("EthernetInterfaces do not match physical Ethernet ports")

    @staticmethod
    def gpu_details(fetch, value):
        from concurrent.futures import ThreadPoolExecutor

        def read(item):
            slot, suffix, kind, unit, sensor_type = item
            gpu = f"HGX_GPU_{slot}"
            ident = gpu + "_" + suffix
            path = f"/redfish/v1/Chassis/{gpu}/Sensors/{ident}"
            row = fetch(path)
            result = value(row, unit, sensor_type) if row.get("Id") == ident else None
            return dict(kind=kind, id=ident, name=ident, gpu=slot, value=result,
                        unit=unit, available=result is not None, source=path, estimated=False)

        fields = [("TEMP_0", "gpu_temperature", "Cel", "Temperature"),
                  ("DRAM_0_Temp_0", "hbm_temperature", "Cel", "Temperature"),
                  ("Power_0", "gpu_device_power", "W", "Power")]
        with ThreadPoolExecutor(max_workers=3) as pool:
            return list(pool.map(read, [(i, *f) for i in range(8) for f in fields]))

    def fan_control(self, device, action):
        from nodetools_runtime.errors import CapUnsupported, TransportError, WriteRedirect
        from nodetools_runtime.subjects import common
        import time
        manager = "/redfish/v1/Managers/iDRAC.Embedded.1"
        if (action not in ("max", "auto") or not matches(dict(device.vars, system_model="PowerEdge XE9780"))
                or device.vars.get("manager_id", self.read_manager_id) != self.read_manager_id):
            raise CapUnsupported("XE9780 fan control requires the host iDRAC")
        system = common.resource(device, SYSTEM, required=True)
        if (system.get("Manufacturer") != "Dell Inc." or system.get("Model") != "PowerEdge XE9780"
                or manager not in common.member_ids({"Members": (system.get("Links") or {}).get("ManagedBy")})):
            raise CapUnsupported("cannot confirm Dell XE9780 host manager")
        uri = manager + "/Oem/Dell/DellAttributes/System.Embedded.1"
        prefix = "ThermalSettings.1."
        key = prefix + "FanSpeedOffset"
        profile = prefix + "ThermalProfile"
        target = {"max": "Max", "auto": "Off"}[action]

        def read():
            return common.resource(device, uri, required=True).get("Attributes") or {}

        # Request the original representation ETag, without the gzip suffix.
        device.redfish.use_identity_encoding()
        before = read().copy()
        if before.get(key) not in ("Off", "Low", "Medium", "High", "Max") or not before.get(profile):
            raise CapUnsupported("unknown iDRAC thermal settings")
        if before[key] == target:
            return
        try:
            for attempt in range(3):
                reply = device.redfish.patch(uri, {"Attributes": {key: target}})
                if reply[0] != 412 or attempt == 2:
                    common.require_write_success(uri, reply)
                    break
                fresh = read()
                if any(fresh.get(k) != before[k] for k in (key, profile)):
                    raise TransportError("thermal settings changed concurrently")
        except WriteRedirect:
            raise
        except TransportError as exc:
            after = read()
            if after.get(key) != target or after.get(profile) != before[profile]:
                raise TransportError(f"fan offset {target} not confirmed after write: {exc}") from exc
            return
        for poll in range(25):
            after = read()
            if after.get(profile) != before[profile]:
                raise TransportError("thermal profile changed during fan adjustment")
            if after.get(key) == target:
                return
            if poll < 24:
                time.sleep(5)
        raise TransportError(f"fan offset {target} not confirmed by iDRAC")

    def vm(self, device, action, options=None):
        if (action or "status") != "status":
            return super().vm(device, action, options)
        from nodetools_runtime.subjects import common, vm
        system = common.system_path(device, device.vars.get("system_id") or self.read_system_id)
        return self._label_lines(device, vm.status_lines(device, [system]))

    @staticmethod
    def operation_budget(subject, options):
        if (subject, getattr(options, "action", None)) in (("bios", "apply"), ("netboot", "prefer")):
            return 180
        if subject in ("bios", "psu") and options.action in ("base", "opt", "max", "nm", "failover"):
            return 180
        if subject == "inventory":
            return 120
        if subject == "fan" and options.action in ("max", "auto"):
            return 180
        if subject == "monitor" and getattr(options, "gpu_details", False):
            return 90
