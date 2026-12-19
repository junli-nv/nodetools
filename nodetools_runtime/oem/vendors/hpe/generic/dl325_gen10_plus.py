from .models import HpeIlo, _THERMAL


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
    fan_display_unit = "%"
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
                mac = port.get("MacAddress") or port.get("PermanentMACAddress") or "NA"
                label = resource.rsplit("/", 1)[-1] + "/" + str(port.get("Name") or len(rows))
                rows.append((label, str(mac)))
        if not rows:
            raise CapUnsupported("HPE physical Ethernet port list is empty")
        return self._label_lines(device, [label + "," + mac for label, mac in rows])
