"""HPE ProLiant DL325 Gen10 Plus, independently sampled on iLO 5 v2.96."""

from ..fixed_reads import FixedManagementReads
from ..redfish import ReadOnlyCompute

_THERMAL = "/redfish/v1/Chassis/1/Thermal"


class HpeDl325(FixedManagementReads, ReadOnlyCompute):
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

    def __init__(self):
        super().__init__(name="hpe", system_id="1", family="generic")

    def inventory(self, device):
        return self.infrastructure_inventory(device)

    def delete_bmc_user(self, host, name, deadline):
        from ...subjects.hpe_accounts import delete
        return delete(host, name, deadline)

    def macs(self, device, action):
        import re
        from ...errors import CapUnsupported
        from ...subjects import firmware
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
