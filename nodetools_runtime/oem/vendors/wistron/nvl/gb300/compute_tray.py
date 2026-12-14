"""wistron gb300 compute_tray entrypoint."""

from nodetools_runtime.oem.vendors.wistron.nvl.common import AuthError, CapUnsupported, TransportError, TransportTimeout, WISTRON_GB300_TEMP, Wistron, WistronRedfish, common, local_link, netboot


class WistronGb300(WistronRedfish):
    inventory_fixed_caps = (*Wistron.inventory_fixed_caps, "inlet", "monitor", "temp")
    direct_read_sets = WISTRON_GB300_TEMP
    temp_scoped_fallback = True
    hardware_inventory_workers = 4
    monitor_reading_ids = (Wistron.monitor_power_sensor, Wistron.inlet_sensor[1], *Wistron.monitor_hsc_sensors)
    monitor_power_unit = "W"
    monitor_gpu_path = "/redfish/v1/Chassis/HGX_Chassis_0/Sensors/HGX_Chassis_0_TotalGPU_Power_0"
    monitor_snapshot_paths = (
        monitor_gpu_path,
        "/redfish/v1/Chassis/Chassis_0/Sensors/Chassis_0_Front_IO_Temp_0",
        "/redfish/v1/Chassis/Chassis_0/Sensors/Chassis_0_TotalHSC_Power_0",
        "/redfish/v1/Chassis/Chassis_0/ThermalSubsystem/Fans?$expand=.",
    )
    fan_scoped_fallback = True
    psu_sensor_details = True
    psu_sensor_collection_fallback = True
    psu_read_sensors = tuple(
        (Wistron.monitor_hsc_chassis, sensor_id, name)
        for sensor_id, name in Wistron.monitor_hsc_sensors.values()
    )

    def eventlog(self, device, action):
        if action != "bmc":
            return super().eventlog(device, action)
        manager = device.vars.get("manager_id") or "BMC_0"
        parent = local_link({"@odata.id": "/redfish/v1/Managers/" + manager})
        if not parent or "/" in manager:
            raise CapUnsupported("invalid Redfish manager_id")
        path = parent + "/LogServices/EventLog/Entries"
        lines = common.log_lines(device, path, sep="\t", require_members=True)
        return [f"{device.name}[BMC]: {line}" for line in lines or ["No event log entries"]]

    def _boot_system_path(self, device):
        return netboot.system_path(device)

    def _boot_members(self, device, expand=True):
        try:
            return super()._boot_members(device, expand)
        except (AuthError, TransportTimeout):
            raise
        except TransportError:
            if not expand:
                raise
            return super()._boot_members(device, expand=False)




ADAPTER_CLASS = WistronGb300
REGISTRATION_SCOPE = 'model-registration'
