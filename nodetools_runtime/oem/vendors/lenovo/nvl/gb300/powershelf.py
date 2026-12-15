"""Independent lenovo GB300 powershelf implementations and component layouts."""

from nodetools_runtime.caps import common as sensor_common
from nodetools_runtime.config import DEFAULT_CHASSIS
from nodetools_runtime.errors import AuthError
from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.errors import TransportError
from nodetools_runtime.errors import TransportTimeout
from nodetools_runtime.subjects import common
from nodetools_runtime.subjects import inventory
from nodetools_runtime.oem.fixed_reads import FixedManagementReads
from nodetools_runtime.oem.redfish import RedfishDiscovery

DELTA_GB300_TEMP = {'temp': [{'path': '/redfish/v1/Chassis/PowerShelf_0/ThermalSubsystem/ThermalMetrics',
           'kind': 'TemperatureReadingsCelsius',
           'readings': {'bmc_temp': {'unit': 'Cel',
                                     'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/bmc_temp',
                                     'nullable': False},
                        'hotswap_temp': {'unit': 'Cel',
                                         'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/hotswap_temp',
                                         'nullable': False},
                        'ps1_temp_clip_minus': {'unit': 'Cel',
                                                'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps1_temp_clip_minus',
                                                'nullable': False},
                        'ps1_temp_clip_plus': {'unit': 'Cel',
                                               'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps1_temp_clip_plus',
                                               'nullable': False},
                        'ps1_temp_hotspot': {'unit': 'Cel',
                                             'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps1_temp_hotspot',
                                             'nullable': False},
                        'ps1_temp_input': {'unit': 'Cel',
                                           'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps1_temp_input',
                                           'nullable': False},
                        'ps1_temp_output': {'unit': 'Cel',
                                            'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps1_temp_output',
                                            'nullable': False},
                        'rtc_temp': {'unit': 'Cel',
                                     'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/rtc_temp',
                                     'nullable': False},
                        'ps2_temp_clip_minus': {'unit': 'Cel',
                                                'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps2_temp_clip_minus',
                                                'nullable': False},
                        'ps2_temp_clip_plus': {'unit': 'Cel',
                                               'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps2_temp_clip_plus',
                                               'nullable': False},
                        'ps2_temp_hotspot': {'unit': 'Cel',
                                             'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps2_temp_hotspot',
                                             'nullable': False},
                        'ps2_temp_input': {'unit': 'Cel',
                                           'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps2_temp_input',
                                           'nullable': False},
                        'ps3_temp_clip_minus': {'unit': 'Cel',
                                                'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps3_temp_clip_minus',
                                                'nullable': False},
                        'ps3_temp_clip_plus': {'unit': 'Cel',
                                               'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps3_temp_clip_plus',
                                               'nullable': False},
                        'ps3_temp_hotspot': {'unit': 'Cel',
                                             'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps3_temp_hotspot',
                                             'nullable': False},
                        'ps3_temp_input': {'unit': 'Cel',
                                           'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps3_temp_input',
                                           'nullable': False},
                        'ps4_temp_clip_minus': {'unit': 'Cel',
                                                'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps4_temp_clip_minus',
                                                'nullable': False},
                        'ps4_temp_clip_plus': {'unit': 'Cel',
                                               'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps4_temp_clip_plus',
                                               'nullable': False},
                        'ps3_temp_output': {'unit': 'Cel',
                                            'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps3_temp_output',
                                            'nullable': False},
                        'ps4_temp_hotspot': {'unit': 'Cel',
                                             'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps4_temp_hotspot',
                                             'nullable': False},
                        'ps4_temp_input': {'unit': 'Cel',
                                           'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps4_temp_input',
                                           'nullable': False},
                        'ps4_temp_output': {'unit': 'Cel',
                                            'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps4_temp_output',
                                            'nullable': False},
                        'ps6_temp_clip_minus': {'unit': 'Cel',
                                                'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps6_temp_clip_minus',
                                                'nullable': False},
                        'ps6_temp_clip_plus': {'unit': 'Cel',
                                               'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps6_temp_clip_plus',
                                               'nullable': False},
                        'ps6_temp_hotspot': {'unit': 'Cel',
                                             'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps6_temp_hotspot',
                                             'nullable': False},
                        'ps6_temp_input': {'unit': 'Cel',
                                           'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps6_temp_input',
                                           'nullable': False},
                        'ps6_temp_output': {'unit': 'Cel',
                                            'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps6_temp_output',
                                            'nullable': False},
                        'ps2_temp_output': {'unit': 'Cel',
                                            'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps2_temp_output',
                                            'nullable': False},
                        'ps5_temp_clip_minus': {'unit': 'Cel',
                                                'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps5_temp_clip_minus',
                                                'nullable': False},
                        'ps5_temp_clip_plus': {'unit': 'Cel',
                                               'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps5_temp_clip_plus',
                                               'nullable': False},
                        'ps5_temp_hotspot': {'unit': 'Cel',
                                             'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps5_temp_hotspot',
                                             'nullable': False},
                        'ps5_temp_input': {'unit': 'Cel',
                                           'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps5_temp_input',
                                           'nullable': False},
                        'ps5_temp_output': {'unit': 'Cel',
                                            'source': '/redfish/v1/Chassis/PowerShelf_0/Sensors/ps5_temp_output',
                                            'nullable': False}}}]}
LITEON_PF1333 = {'fan': [{'path': '/redfish/v1/Chassis/powershelf/Thermal',
          'kind': 'Fans',
          'readings': {'p0_fan1': {'unit': 'RPM'},
                       'p1_fan1': {'unit': 'RPM'},
                       'p2_fan1': {'unit': 'RPM'},
                       'p3_fan1': {'unit': 'RPM'},
                       'p4_fan1': {'unit': 'RPM'},
                       'p5_fan1': {'unit': 'RPM'}}}],
 'temp': [{'path': '/redfish/v1/Chassis/powershelf/Thermal',
           'kind': 'Temperatures',
           'readings': {'DC_temp_minus': {'unit': 'Cel'},
                        'DC_temp_plus': {'unit': 'Cel'},
                        'p0_ambient': {'unit': 'Cel'},
                        'p0_exhaust': {'unit': 'Cel'},
                        'p0_hotspot': {'unit': 'Cel'},
                        'p1_ambient': {'unit': 'Cel'},
                        'p1_exhaust': {'unit': 'Cel'},
                        'p1_hotspot': {'unit': 'Cel'},
                        'p2_ambient': {'unit': 'Cel'},
                        'p2_exhaust': {'unit': 'Cel'},
                        'p2_hotspot': {'unit': 'Cel'},
                        'p3_ambient': {'unit': 'Cel'},
                        'p3_exhaust': {'unit': 'Cel'},
                        'p3_hotspot': {'unit': 'Cel'},
                        'p4_ambient': {'unit': 'Cel'},
                        'p4_exhaust': {'unit': 'Cel'},
                        'p4_hotspot': {'unit': 'Cel'},
                        'p5_ambient': {'unit': 'Cel'},
                        'p5_exhaust': {'unit': 'Cel'},
                        'p5_hotspot': {'unit': 'Cel'},
                        'chassis_temperature': {'unit': 'Cel'}}}]}


_PSU_NAME_HINTS = ("psu", "hsc", "pwr", "power supply")


class DeltaPowerShelf(RedfishDiscovery):
    name = "delta"

    @staticmethod
    def psu_health(detail):
        oem = (detail.get("Oem") or {}).get("deltaenergysystems") or {}
        if isinstance(oem.get("Power"), bool):
            return "On" if oem["Power"] else "Off"

    def infrastructure_inventory(self, device):
        discovery_error = None
        try:
            rows = inventory._firmware_rows(device, self._firmware_inventory_path(device))
        except (AuthError, TransportTimeout):
            raise
        except (CapUnsupported, TransportError) as exc:
            discovery_error = exc
            rows = []
        if rows:
            return inventory._format_firmware(device, rows)

        manager = "/redfish/v1/Managers/" + (device.vars.get("manager_id") or "PMC_0")
        chassis = device.vars.get("chassis_id") or "chassis"
        supplies = "/redfish/v1/Chassis/" + chassis + "/PowerSubsystem/PowerSupplies"
        controller = common.resource(device, manager)
        if controller.get("FirmwareVersion"):
            rows.append([controller.get("Id") or "PMC_0", controller["FirmwareVersion"],
                         manager, "FirmwareVersion"])
        for path in common.member_ids(common.resource(device, supplies)):
            if not path.startswith(supplies + "/"):
                continue
            supply = common.resource(device, path)
            if supply.get("FirmwareVersion"):
                ident = supply.get("Id") or path.rsplit("/", 1)[-1]
                rows.append(["PSU_" + str(ident), supply["FirmwareVersion"],
                             path, "FirmwareVersion"])
        if not rows and discovery_error is not None:
            raise discovery_error
        return inventory._format_firmware(device, rows)


def legacy_psu_readings(device):
    rf = device.redfish

    def scan(cid):
        data = rf.get(
            "/redfish/v1/Chassis/{}/Oem/deltaenergysystems/AllSensors".format(cid)
        )
        if not isinstance(data, dict):
            return []
        out = []
        for sensor in data.get("Sensors", []) or []:
            dtype = (sensor.get("ReadingType") or "").lower()
            name = (sensor.get("DeviceName") or sensor.get("SensorName") or "").lower()
            if "power" not in dtype and not any(h in name for h in _PSU_NAME_HINTS):
                continue
            out.append(
                sensor_common.reading(
                    sensor.get("SensorName") or sensor.get("DeviceName"),
                    sensor.get("DeviceName"),
                    sensor_common.num(sensor.get("Reading")),
                    sensor.get("State") or "Unknown",
                )
            )
        return out

    chassis = sensor_common.chassis_list(device, DEFAULT_CHASSIS)
    return sensor_common.dedup_readings(sensor_common.flatten(sensor_common.map_chassis(scan, chassis)))


class DeltaPowerShelfGb300(FixedManagementReads, DeltaPowerShelf):
    inventory_fixed_caps = ("fan", "psu", "temp")
    direct_read_sets = DELTA_GB300_TEMP
    temp_scoped_fallback = True
    fan_subsystem_chassis = ("PowerShelf_0",)
    fan_subsystem_count = 12
    fan_scoped_fallback = True
    psu_read_endpoint = ("PowerShelf_0", "modern")
    psu_read_count = 6
    read_chassis_id = "PowerShelf_0"
    read_manager_id = "PMC_0"

    def infrastructure_eventlog(self, device, action):
        if action != "status":
            return super().infrastructure_eventlog(device, action)
        manager = device.vars.get("manager_id") or self.read_manager_id
        root = f"/redfish/v1/Managers/{manager}/LogServices/"
        lines = []
        try:
            for name in ("EventLog", "Dump", "FaultLog"):
                lines.extend(common.log_lines(device, root + name + "/Entries", require_members=True))
        except (AuthError, TransportTimeout):
            raise
        except TransportError:
            return super().infrastructure_eventlog(device, action)
        return self._label_lines(device, lines or ["No event log entries"])

    def infrastructure_inventory(self, device):
        try:
            rows = super().infrastructure_inventory(device)
        except (AuthError, TransportTimeout):
            raise
        except (CapUnsupported, TransportError):
            rows = []
        if rows:
            return rows
        return DeltaPowerShelf.infrastructure_inventory(self, device)


class LiteOnPowerShelf(FixedManagementReads, RedfishDiscovery):
    name = "liteon"
    read_manager_id = "bmc"
    read_system_id = "system"
    read_chassis_id = "powershelf"
    read_log_paths = {
        "status": (("Managers", "manager_id", "bmc"), "/LogServices/EventLog/Entries"),
    }
    # PF-1333-7RB/9RB have two chassis aliases for the same shelf.
    # Modern resources supply identity; legacy Power supplies input watts.
    psu_read_endpoint = ("powershelf", "both")
    psu_legacy_slots = ("powershelf", "powerdevice", 6)
    inventory_fixed_caps = ("psu", "fan", "temp")
    direct_read_sets = LITEON_PF1333
    _infrastructure_eventlog_actions = ("status", "clear")

    def infrastructure_inventory(self, device):
        rows = inventory._firmware_rows(device, self._firmware_inventory_path(device))
        missing = [row for row in rows if str(row[0]).startswith("FW_PSU_") and _missing_version(row[1])]
        if missing:
            modules = _psu_inventory(device)
            if len(modules) >= len(missing):
                rows = [row for row in rows if row not in missing]
            else:
                for row in missing:
                    row[1] = "N/A"
            rows.extend(modules)
        if not any(str(row[0]).startswith(("FW_PSU_", "PSU_")) for row in rows):
            rows.extend(_psu_inventory(device))
        return inventory._format_firmware(device, rows)


def _missing_version(version):
    return version is None or str(version).strip().lower() in ("", "null", "n/a")


def _psu_inventory(device):
    chassis = device.vars.get("chassis_id") or "powershelf"
    path = "/redfish/v1/Chassis/{}/PowerSubsystem/PowerSupplies".format(chassis)
    modules = {}
    for oid in common.member_ids(common.resource(device, path)):
        data = common.resource(device, oid)
        ident, version = data.get("Id"), data.get("FirmwareVersion")
        if ident is not None:
            label = "PSU_{}".format(ident)
            modules[label] = [label, "N/A" if _missing_version(version) else version, oid, "FirmwareVersion"]
    return [modules[label] for label in sorted(modules)]


class FlexPowerShelf(RedfishDiscovery):
    """Use standard Redfish discovery for the currently supported reads."""

    name = "flex"


class MegmeetPowerShelf(RedfishDiscovery):
    """Use standard Redfish discovery for the currently supported reads."""

    name = "megmeet"

DeltaPowerShelf.legacy_psu_reader = staticmethod(legacy_psu_readings)

product_vendor = 'lenovo'
generation = "gb300"
role = "powershelf"
historical_validation = "operator-confirmed"
adapters = {"delta": DeltaPowerShelfGb300(), "liteon": LiteOnPowerShelf(), "flex": FlexPowerShelf(), "megmeet": MegmeetPowerShelf()}


def resolve(component_oem):
    """Choose only this product model's own implementation."""
    adapter = adapters.get(component_oem)
    if adapter is None:
        raise CapUnsupported(
            f"{product_vendor} GB300 powershelf: no local implementation for "
            f"{component_oem!r}; use the component's actual identity")
    return adapter
