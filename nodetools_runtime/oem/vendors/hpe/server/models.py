"""HPE ProLiant models with independently sampled iLO layouts."""

from nodetools_runtime.oem.fixed_reads import FixedManagementReads
from nodetools_runtime.oem.redfish import ReadOnlyCompute

_THERMAL = "/redfish/v1/Chassis/1/Thermal"


class HpeIlo(FixedManagementReads, ReadOnlyCompute):
    """Shared iLO mechanisms; concrete models declare their own layouts."""

    def __init__(self):
        super().__init__(name="hpe", system_id="1", family="generic")

    def inventory(self, device):
        return self.infrastructure_inventory(device)

    def delete_bmc_user(self, host, name, deadline):
        from nodetools_runtime.subjects.hpe_accounts import delete
        return delete(host, name, deadline)


class HpeDl325(HpeIlo):
    product_name = "ProLiant DL325 Gen10 Plus"
    system_id = "1"
    bmc_id = "1"
    read_manager_id = "1"
    read_chassis_id = "1"
    bios_system = "1"
    bootorder_system = "1"
    fan_actions = ()
    bmc_user_auto_sol = False
    inventory_fixed_caps = ("fan", "psu", "temp", "inlet", "monitor")
    fan_read_chassis = ("1",)
    temp_read_chassis = "1"
    temp_scoped_fallback = True
    psu_scoped_fallback = True
    monitor_preferred_chassis = "1"
    monitor_power_member = "0"
    monitor_required_kinds = ("node_power", "inlet")
    monitor_psu_count = 2
    inlet_thermal_id = "0"
    psu_read_chassis = ("1",)
    psu_read_endpoint = ("1", "legacy")
    psu_legacy_slots = ("1", "", 2)
    psu_legacy_power_field = "LastPowerOutputWatts"
    psu_reading_field = "output_watts"
    direct_read_sets = {
        "fan": ({
            "path": _THERMAL, "kind": "Fans",
            "readings": {str(i): {"unit": "Percent"} for i in range(8)},
        },),
        "temp": ({
            "path": _THERMAL, "kind": "Temperatures",
            "readings": {str(i): {"unit": "Cel"} for i in range(35)},
        },),
    }

    def macs(self, device, action):
        import re
        from nodetools_runtime.errors import CapUnsupported
        from nodetools_runtime.subjects import firmware
        ident = device.vars.get("system_id") or self.read_system_id
        path = "/redfish/v1/Systems/" + ident + "/BaseNetworkAdapters"
        rows = []
        for resource, adapter in firmware.collection(device, path, required=True):
            ports = adapter.get("PhysicalPorts")
            if not isinstance(ports, list) or not ports:
                raise CapUnsupported("HPE adapter reports no physical Ethernet ports")
            for port in ports:
                mac = str(port.get("MacAddress") or "")
                raw = re.sub(":|-", "", mac).lower()
                if not re.fullmatch("[0-9a-f]{12}", raw) or raw in ("0"*12, "f"*12):
                    raise CapUnsupported("HPE Ethernet port has no valid MAC address")
                rows.append((resource.rsplit("/", 1)[-1] + "/" + str(port.get("Name") or len(rows)),
                             ":".join(raw[i:i+2] for i in range(0, 12, 2))))
        if not rows or len({mac for _, mac in rows}) != len(rows):
            raise CapUnsupported("HPE physical Ethernet port list is empty or duplicated")
        return self._label_lines(device, [label + "," + mac for label, mac in rows])


class HpeDl380Gen11(HpeIlo):
    """DL380 Gen11 / iLO 6 v1.80; shares iLO paths, not DL325 evidence."""

    product_name = "ProLiant DL380 Gen11"
    system_id = "1"
    bmc_id = "1"
    read_manager_id = "1"
    read_chassis_id = "1"
    bios_system = "1"
    bootorder_system = "1"
    bmc_user_auto_sol = False
    inventory_fixed_caps = ("fan", "psu", "temp", "inlet", "monitor")
    fan_read_chassis = ("1",)
    temp_read_chassis = "1"
    temp_scoped_fallback = True
    psu_scoped_fallback = True
    monitor_preferred_chassis = "1"
    monitor_power_member = "0"
    monitor_required_kinds = ("node_power", "inlet")
    monitor_psu_count = 2
    inlet_thermal_id = "0"
    psu_read_chassis = ("1",)
    psu_read_endpoint = ("1", "legacy")
    psu_legacy_slots = ("1", "", 2)
    psu_legacy_power_field = "LastPowerOutputWatts"
    psu_reading_field = "output_watts"
    fan_scoped_fallback = True
    direct_read_sets = {
        "fan": ({
            "path": _THERMAL, "kind": "Fans",
            "readings": {str(i): {"unit": "Percent"} for i in range(6)},
        },),
        "temp": ({
            "path": _THERMAL, "kind": "Temperatures",
            "readings": {str(i): {"unit": "Cel"} for i in range(40)},
        },),
    }

    fan_actions = ("auto", "max")

    def fan_control(self, device, action):
        import nodetools_runtime.oem.vendors.hpe.server.controls as hpe_controls
        return hpe_controls.fan_control(device, action)
    vm_write_supported = True
    vm_protocols = ("http", "https")
    vm_mount_steps = ("insert",)
    vm_extra_actions = ()

    def vm_prepare(self, device, options):
        import nodetools_runtime.oem.vendors.hpe.server.controls as hpe_controls
        hpe_controls.prepare_media(device, options)
        return []

    def vm(self, device, action, options=None):
        import nodetools_runtime.oem.vendors.hpe.server.controls as hpe_controls
        return self._label_lines(device, hpe_controls.media(device, action or "status", options))

    def macs(self, device, action):
        import nodetools_runtime.oem.vendors.hpe.server.reads as hpe_reads
        return self._label_lines(device, hpe_reads.macs(device))

    def bootorder(self, device, action):
        import nodetools_runtime.oem.vendors.hpe.server.reads as hpe_reads
        self._require_status(device, action or "status")
        return self._label_lines(device, hpe_reads.bootorder(device))


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.generic.hpe', ('HpeIlo', 'HpeDl325', 'HpeDl380Gen11'), alias=True)
