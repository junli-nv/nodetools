from .models import HpeIlo, _THERMAL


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
        import nodetools_runtime.oem.vendors.hpe.generic.controls as hpe_controls
        return hpe_controls.fan_control(device, action)
    vm_write_supported = True
    vm_protocols = ("http", "https")
    vm_mount_steps = ("insert",)
    vm_extra_actions = ()

    def vm_prepare(self, device, options):
        import nodetools_runtime.oem.vendors.hpe.generic.controls as hpe_controls
        hpe_controls.prepare_media(device, options)
        return []

    def vm(self, device, action, options=None):
        import nodetools_runtime.oem.vendors.hpe.generic.controls as hpe_controls
        return self._label_lines(device, hpe_controls.media(device, action or "status", options))

    def macs(self, device, action):
        import nodetools_runtime.oem.vendors.hpe.generic.reads as hpe_reads
        return self._label_lines(device, hpe_reads.macs(device))

    def bootorder(self, device, action):
        import nodetools_runtime.oem.vendors.hpe.generic.reads as hpe_reads
        self._require_status(device, action or "status")
        return self._label_lines(device, hpe_reads.bootorder(device))
