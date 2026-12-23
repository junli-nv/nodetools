"""DGXB300, BMC 01.01.44."""
import math

from nodetools_runtime.caps import psu
from nodetools_runtime.oem.base import _jq_r
from nodetools_runtime.subjects import common
from nodetools_runtime.transport.collections import collection_members
from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.oem.bios_checks import processor_vendor

from .dgx import DgxBlackwell

_SUPPLIES = "/redfish/v1/Chassis/DGX/PowerSubsystem/PowerSupplies"
_SLOTS = frozenset("PSU_" + str(i) for i in range(12))


_SYSTEM = "/redfish/v1/Systems/DGX"
_BIOS = _SYSTEM + "/Bios"
_SETTINGS = _BIOS + "/SD"
_REGISTRY = "BiosAttributeRegistry108.1.0.8"
_SCHEMA = "BiosAttributeRegistry108.en-US.1.0.8"
_REG_PATH = "/redfish/v1/Registries/" + _SCHEMA + ".json"
_BLOCK = "DGX B300 presets are preview-only (SNC N/A, no Redfish SNC option in BIOS 01.00.08)"

_COMMON_INTEL = {
    "ProcessorVmxEnable": "Disable",
    "NumaEn": "Enable",
    "VirtualNumaEnable": "Disable",
}
BASE_INTEL = {**_COMMON_INTEL, "PctEnable": "Disable"}
OPT_INTEL = {
    **_COMMON_INTEL,
    "TurboMode": "Enable",
    "ProcessorLpEnable": "ALL LPs",
    "ProcessorHWPMEnable": "Native Mode",
    "PwrPerfTuning": "OS Controls EPB",
    "AltEngPerfBIAS": "Performance",
    "LatencyOptimizedMode": "Enabled",
    "PackageCState": "C0/C1 state",
    "ProcessorC1eEnable": "Disable",
    "C6Enable": "Auto",
    "PctEnable": "Enable",
    "WorkLdConfig": "I/O sensitive",
    "UncoreFreqCtrl": "Mode 1",
    "UncoreFreqCtrlIo": "Mode 1",
    "MlcStreamerPrefetcherEnable": "Enable",
    "MlcSpatialPrefetcherEnable": "Enable",
    "DCUStreamerPrefetcherEnable": "Enable",
    "DCUIPPrefetcherEnable": "Enable",
}


def _unavailable(key, target, current, pending, entries):
    matches = [a for a in entries["Attributes"] if a.get("AttributeName") == key]
    if len(matches) != 1:
        return "missing or ambiguous registry entry"
    entry = matches[0]
    if entry.get("ReadOnly") is not False or entry.get("Hidden") or entry.get("GrayOut"):
        return "not writable"
    choices = [v.get("ValueName") for v in entry.get("Value", [])]
    if entry.get("Type") != "Enumeration" or target not in choices:
        return "unsupported target"
    if current.get(key) not in choices or (key in pending and pending[key] not in choices):
        return "missing or invalid BIOS value"
    for rule in entries["Dependencies"]:
        dep = rule["Dependency"]
        if dep.get("MapToAttribute") != key:
            continue
        sources = dep.get("MapFrom", [])
        if len(sources) != 1 or dep.get("MapToProperty") not in ("GrayOut", "Hidden"):
            return "unverified dependency"
        src = sources[0]
        name = src.get("MapFromAttribute")
        if (src.get("MapFromCondition") != "EQU" or src.get("MapFromProperty") != "CurrentValue"
                or name not in current or src.get("MapFromValue") in (current[name], pending.get(name))):
            return "blocked by dependency on " + str(name)
    return None


def _bios_state(device):
    system = common.resource(device, _SYSTEM, required=True)
    summary = system.get("ProcessorSummary")
    if (device.vars.get("system_id", "DGX") != "DGX"
            or system.get("Manufacturer") != "NVIDIA" or system.get("Model") != "DGXB300"
            or system.get("BiosVersion") != "01.00.08"
            or not isinstance(summary, dict) or not isinstance(summary.get("Model"), str)
            or processor_vendor(device, _SYSTEM, system) != "intel"
            or "6776P" not in summary["Model"].split()):
        raise CapUnsupported("BIOS profile requires NVIDIA DGXB300 / Xeon 6776P / 01.00.08")
    active = common.resource(device, _BIOS, required=True)
    link = (active.get("@Redfish.Settings") or {}).get("SettingsObject") or {}
    if link.get("@odata.id") != _SETTINGS or active.get("AttributeRegistry") != _REGISTRY:
        raise CapUnsupported("Unexpected DGX BIOS settings path or registry")
    staged = common.resource(device, _SETTINGS, required=True)
    registry = common.resource(device, _REG_PATH, required=True)
    entries = registry.get("RegistryEntries") or {}
    current, pending = active.get("Attributes"), staged.get("Attributes")
    if (staged.get("AttributeRegistry") != _REGISTRY or registry.get("Id") != _SCHEMA
            or not isinstance(current, dict) or not isinstance(pending, dict)
            or not isinstance(entries.get("Attributes"), list)
            or not isinstance(entries.get("Dependencies"), list)):
        raise CapUnsupported("Invalid DGX BIOS attributes or registry")
    return current, pending, entries


def _preview(device, profile):
    current, pending, entries = _bios_state(device)
    rows = []
    for key, target in profile.items():
        reason = _unavailable(key, target, current, pending, entries)
        if reason:
            if key in _COMMON_INTEL or profile is BASE_INTEL:
                raise CapUnsupported(key + ": " + reason)
            rows.append(device.name + ": SKIP " + key + ": " + reason)
            continue
        state = "OK" if current[key] == pending.get(key, current[key]) == target else "DIFF"
        rows.append("{}: {} {} active={} pending={} target={}".format(
            device.name, state, key, current[key], pending.get(key, "<none>"), target))
    return rows + [device.name + ": BLOCKED " + _BLOCK]


class DgxB300(DgxBlackwell):
    product_name = "DGX B300"
    bios_base_preset = True

    def bios(self, device, action):
        if action == "base":
            raise CapUnsupported(_BLOCK)
        if action == "pending":
            active = common.resource(device, _BIOS, required=True)
            link = (active.get("@Redfish.Settings") or {}).get("SettingsObject") or {}
            if link.get("@odata.id") != _SETTINGS:
                raise CapUnsupported("Unexpected DGX BIOS settings path")
            rows = self._bios_rows_at(device, _SETTINGS, self._BIOS_EXCLUDES, sort=True)
            return [self._label(device, row) for row in rows or ["No pending BIOS settings"]]
        return super().bios(device, action)

    def stage_bios_updates(self, device, updates):
        current, pending, entries = _bios_state(device)
        requested = {}
        for update in updates:
            key, sep, value = update.partition("=")
            if not sep or not key or not value or "password" in key.lower() or key in requested:
                raise CapUnsupported("Expected unique non-password BIOS attributes as KEY=VALUE")
            requested[key] = value

        changes = {}
        for key, value in requested.items():
            reason = _unavailable(key, value, current, pending, entries)
            if not reason:
                reason = _unavailable(key, value, current, {**pending, **requested}, entries)
            if reason:
                raise CapUnsupported(key + ": " + reason)
            staged = pending.get(key, current[key])
            if staged == value:
                continue
            if staged != current[key]:
                raise CapUnsupported(key + ": conflicting pending value; check nodebios pending")
            changes[key] = value

        if not changes:
            return [self._label(device, "Requested values already active or staged; no write")]
        result = common.patch(device, _SETTINGS, {"Attributes": changes})
        common.require_write_success(_SETTINGS, result)
        confirmed = common.resource(device, _SETTINGS, required=True).get("Attributes")
        if not isinstance(confirmed, dict) or any(
                confirmed.get(k) != v for k, v in requested.items() if k in changes or k in pending):
            raise TransportError(f"BIOS write not confirmed. Check ./nodebios {device.name} pending")
        return [self._label(device, "BIOS settings staged and verified. Reboot separately to apply.")]

    def bios_base_preview(self, device):
        return _preview(device, BASE_INTEL)

    def bios_opt(self, device, dry_run=False):
        if not dry_run:
            raise CapUnsupported(_BLOCK)
        return _preview(device, OPT_INTEL)

    fan_read_ipmi = False
    temp_read_chassis = "DGX"
    inventory_fixed_caps = (*DgxBlackwell.inventory_fixed_caps, "inlet")
    inlet_thermal_name = "TEMP_AMBIENT"

    network_inventory_chassis = ("DGX",)
    read_manager_id = "BMC"
    monitor_chassis = "DGX"
    monitor_power_control = "Chassis Power Control"
    monitor_gpu_path = "/redfish/v1/Chassis/HGX_Chassis_0/Sensors/HGX_Chassis_0_TotalGPU_Power_0"

    def monitor_gpu_sensor(self, device):
        # The HGX controller can time out while only standby power is present.
        system = common.resource(device, _SYSTEM)
        if system.get("PowerState") != "On":
            return {}
        return common.resource(device, self.monitor_gpu_path)

    @staticmethod
    def _firmware_rows(device):
        from nodetools_runtime.config import DEFAULT_REDFISH_TIMEOUT
        from nodetools_runtime.errors import TransportTimeout

        path = "/redfish/v1/UpdateService/FirmwareInventory"
        rf = device.redfish
        opts = getattr(device, "options", None)
        extra = {}
        if (getattr(rf, "timeout", None) == DEFAULT_REDFISH_TIMEOUT
                and not getattr(opts, "timeout_explicit", False)
                and not any(device.vars.get(k) for k in ("timeout", "redfish_timeout"))):
            extra["timeout"] = 20
        data = rf.get(path, **extra)
        if not isinstance(data, dict) or "error" in data:
            if getattr(rf, "timeout_reason", None):
                raise TransportTimeout(f"{rf.timeout_reason} {path}")
            raise TransportError("no firmware data at " + path)
        members = common.member_ids(data)
        rows = ((data.get("Oem") or {}).get("Ami") or {}).get("FirmwareInventory")
        if (not members or not all(isinstance(x, str) for x in members)
                or len(set(members)) != len(members)
                or len(members) != len(data["Members"])
                or len(members) != data.get("Members@odata.count")
                or data.get("Members@odata.nextLink")
                or not isinstance(rows, list) or len(rows) != len(members)):
            raise TransportError("incomplete DGX firmware collection")
        by_uri = {}
        for row in rows:
            uri = row.get("DataSourceUri") if isinstance(row, dict) else None
            if (not isinstance(uri, str) or uri not in members or uri in by_uri
                    or not isinstance(row.get("Name"), str) or not row["Name"]
                    or uri != path + "/" + row["Name"]
                    or not row.get("Version")):
                raise TransportError("invalid DGX firmware member")
            by_uri[uri] = row
        return rows, [by_uri[uri] for uri in members]

    def firmware_inventory(self, device):
        rows, _ = self._firmware_rows(device)
        return [self._label(device, "{Name},{Version}".format(**r)) for r in rows]

    def firmware_summary(self, device):
        if (any(device.vars.get(k) for k in ("system_id", "manager_id", "chassis_id"))
                or device.vars.get("gpu") not in (None, "b300")
                or device.vars.get("system_model") not in (None, "DGXB300")):
            return None
        system = common.resource(device, _SYSTEM)
        if (system.get("Model") != "DGXB300" or system.get("Manufacturer") != "NVIDIA"
                or system.get("@odata.id", _SYSTEM) != _SYSTEM):
            return None
        manager = common.resource(device, "/redfish/v1/Managers/BMC", required=True)
        if not system.get("BiosVersion") or not manager.get("FirmwareVersion"):
            raise TransportError("missing DGX BIOS or BMC version")
        _, rows = self._firmware_rows(device)
        lines = ["{Model} BIOS  {BiosVersion}".format(**system),
                 "{} BMC   {}".format(manager.get("Model") or manager["Id"], manager["FirmwareVersion"])]
        if system.get("PowerState") == "Off":
            version = next((r["Version"] for r in rows if r["Name"] == "HGX_FW_BMC_0"), None)
            if not version:
                raise TransportError("missing HGX firmware inventory version")
            lines.append("HGX_FW_BMC_0 BMC   " + version)
        else:
            hgx = common.resource(device, "/redfish/v1/Managers/HGX_BMC_0", required=True)
            if not hgx.get("FirmwareVersion"):
                raise TransportError("missing HGX manager firmware version")
            lines.append("{} BMC   {}".format(hgx.get("Model") or hgx["Id"], hgx["FirmwareVersion"]))
        return lines + ["{Name}  {Version}".format(**r) for r in rows]

    fan_scoped_fallback = True
    direct_read_sets = {
        "fan": ({
            "path": "/redfish/v1/Chassis/DGX/Thermal",
            "kind": "Fans",
            "readings": {str(i): {"unit": "RPM"} for i in range(64)},
        },),
    }

    @staticmethod
    def matches_inlet_system(device):
        if (device.vars.get("system_id") not in (None, "DGX")
                or device.vars.get("chassis_id") not in (None, "DGX")):
            return False
        system = device.redfish.get(_SYSTEM)
        if (not isinstance(system, dict) or not system.get("Model")
                or system.get("@odata.id", _SYSTEM) != _SYSTEM):
            raise TransportError("Cannot identify DGX inlet sensor from " + _SYSTEM)
        if system["Model"] != "DGXB300":
            return False
        if system.get("Manufacturer") != "NVIDIA":
            raise TransportError("Unexpected DGXB300 manufacturer")
        return True

    @staticmethod
    def confirmed_absent_fans(device, entries):
        """The powered-off chassis omits Reading for all 40 chassis rotors."""
        if len(entries) != 64 or device.vars.get("system_id") not in (None, "DGX"):
            return set()
        missing = [x for x in entries if isinstance(x, dict)
                   and (x.get("Status") or {}).get("State") == "Absent"]
        if len(missing) != 40:
            return set()
        chassis = {"SPD_FAN_{}_{}_{}".format(bank, slot, side)
                   for bank in range(1, 5) for slot in range(1, 6) for side in "FR"}
        supplies = {"SPD_FAN_PSU{}_{}".format(slot, side)
                    for slot in range(12) for side in "FR"}
        if (any(not isinstance(x, dict) or x.get("ReadingUnits") != "RPM" for x in entries)
                or {x.get("Name") for x in entries} != chassis | supplies
                or {x.get("Name") for x in missing} != chassis
                or any(x.get("Reading") is not None for x in missing)):
            return set()
        path = "/redfish/v1/Systems/DGX"
        host = device.redfish.get(path)
        if (isinstance(host, dict) and host.get("@odata.id") == path
                and host.get("Id") == "DGX" and host.get("Model") == "DGXB300"
                and host.get("PowerState") == "Off" and "error" not in host):
            return {x.get("MemberId") for x in missing}
        return set()

    @staticmethod
    def _slot_health(rf, slot):
        """Fallback indication from the discrete status and output power sensors."""
        sensors = []
        for prefix in ("STATUS_PSU", "PWR_PSU"):
            ident = prefix + slot[4:]
            path = "/redfish/v1/Chassis/DGX/Sensors/" + ident
            sensor = rf.get(path)
            if (not isinstance(sensor, dict) or "error" in sensor
                    or sensor.get("@odata.id") != path or sensor.get("Id") != ident
                    or not isinstance(sensor.get("Status"), dict)):
                sensor = {}
            sensors.append(sensor)
        presence, power = sensors
        states = [sensor.get("Status", {}) for sensor in sensors]
        for severity in ("Critical", "Warning"):
            if any(status.get("Health") == severity for status in states):
                return severity
        if any(status.get("State") != "Enabled" for status in states):
            return "Unknown"
        # On 01.01.44, Reading 1 matches IPMI presence only. Require
        # independent output sensor health before reporting a normal slot.
        watts = power.get("Reading")
        if (type(presence.get("Reading")) is int and presence["Reading"] == 1
                and states[0].get("Health", "OK") == "OK"
                and states[1].get("Health") == "OK" and power.get("ReadingType") == "Power"
                and power.get("ReadingUnits", "W") == "W"
                and type(watts) in (int, float) and math.isfinite(watts) and watts >= 0):
            return "OK"
        return "Unknown"

    def psu_read(self, device):
        if device.vars.get("chassis_id") not in (None, "DGX"):
            return None
        rf = device.redfish
        for suffix in ("?$expand=*($levels=2)", "?$expand=.", ""):
            data = rf.get(_SUPPLIES + suffix)
            if not isinstance(data, dict) or data.get("@odata.id") != _SUPPLIES:
                continue
            members = data.get("Members")
            if (not isinstance(members, list) or len(members) != len(_SLOTS)
                    or data.get("Members@odata.nextLink")
                    or data.get("Members@odata.count", len(members)) != len(members)):
                continue
            rows = self._read_supplies(rf, members)
            if rows.keys() == _SLOTS:
                return list(rows.values())
        raise TransportError("incomplete psu data: expected 12 DGX power supply output readings")

    def _read_supplies(self, rf, members):
        rows = {}
        for member in members:
            path = member.get("@odata.id") if isinstance(member, dict) else None
            slot = path.rsplit("/", 1)[-1] if isinstance(path, str) else None
            if slot not in _SLOTS or slot in rows or path != _SUPPLIES + "/" + slot:
                return {}
            detail = member if "Id" in member else rf.get(path)
            if (not isinstance(detail, dict) or detail.get("Id") != slot
                    or detail.get("@odata.id") != path
                    or not isinstance(detail.get("Metrics"), dict)
                    or detail["Metrics"].get("@odata.id") != path + "/Metrics"):
                return {}
            metrics = detail["Metrics"]
            if "OutputPowerWatts" not in metrics:
                metrics = rf.get(path + "/Metrics")
            if not isinstance(metrics, dict) or metrics.get("@odata.id") != path + "/Metrics":
                return {}
            power = metrics.get("OutputPowerWatts")
            watts = power.get("Reading") if isinstance(power, dict) else None
            if (not isinstance(watts, (float, int)) or isinstance(watts, bool)
                    or not math.isfinite(watts) or watts < 0
                    or power.get("DataSourceUri") != "/redfish/v1/Chassis/DGX/Sensors/PWR_PSU" + slot[4:]):
                return {}
            rows[slot] = psu._supply_reading(rf, dict(detail, PowerMetrics=metrics), self)
        for slot, row in rows.items():
            if row["health"] in ("Unknown", "Enabled"):
                row["health"] = self._slot_health(rf, slot)
                row["health_source"] = "STATUS_PSU" + slot[4:] + "+PWR_PSU" + slot[4:]
        return rows

    def _interfaces(self, device, base, fields):
        path = base + "/EthernetInterfaces"
        expanded = path + "?$expand=."
        page = common.resource(device, expanded)
        if not isinstance(page.get("Members"), list):
            expanded = path
            page = common.resource(device, path, required=True)

        def fetch(uri):
            return common.resource(device, uri, required=True)

        lines = []
        for row in collection_members(expanded, fetch, first=page):
            uri = row.get("@odata.id")
            if not isinstance(uri, str) or not uri.startswith(path + "/"):
                raise TransportError("unexpected Ethernet interface at " + path)
            if "Id" not in row or fields[1] not in row:
                row = fetch(uri)
            if not row.get("Id") or row.get("@odata.id", uri) != uri:
                raise TransportError("mismatched interface identity at " + uri)
            lines.append(self._label(device, "\t".join(_jq_r(row.get(k)) for k in fields)))
        return lines

    def macs(self, device, action):
        system = device.vars.get("system_id") or "DGX"
        lines = self._interfaces(device, "/redfish/v1/Systems/" + system,
                                 ("Id", "MACAddress", "UefiDevicePath"))
        return lines + self.bmc_macs(device)

    def bmc_macs(self, device):
        manager = device.vars.get("manager_id") or "BMC"
        return self._interfaces(device, "/redfish/v1/Managers/" + manager,
                                ("Id", "PermanentMACAddress"))

    def _vm_manager_id(self, device):
        return device.vars.get("manager_id") or self.read_manager_id

    @staticmethod
    def operation_budget(subject, options):
        if subject == "vm" and options.action in ("mount", "insert", "eject", "umount"):
            return 60

    vm_write_supported = True
    vm_protocols = ("nfs",)
    vm_extra_actions = ("enable", "stop")

    def vm_prepare(self, device, options):
        from . import dgx_b300_vm
        return dgx_b300_vm.prepare(device, options)

    def vm(self, device, action, options=None):
        from . import dgx_b300_vm
        if (action or "status") == "status" and self._vm_manager_id(device) != "BMC":
            return super().vm(device, "status", options)
        return dgx_b300_vm.run(device, action or "status", options)


def host_manager_candidate(controllers):
    return set(controllers) == {"/redfish/v1/Managers/BMC", "/redfish/v1/Managers/HGX_BMC_0"}


def host_pair(systems):
    path = "/redfish/v1/Systems/DGX"
    if set(systems) == {path, "/redfish/v1/Systems/HGX_Baseboard_0"}:
        host = systems[path]
        if (host.get("Model") == "DGXB300" and host.get("Manufacturer") == "NVIDIA"
                and (host.get("Links") or {}).get("ManagedBy") == [{"@odata.id": "/redfish/v1/Managers/BMC"}]):
            return host
