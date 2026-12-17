"""Wistron GB300 compute tray."""

from nodetools_runtime.errors import AuthError, CapUnsupported, TransportError, TransportTimeout
from nodetools_runtime.subjects import common, netboot
from nodetools_runtime.subjects.boot_nics import local_link
from ..common import Wistron, WistronRedfish
from ..sensors import WISTRON_GB300_TEMP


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


    def macs(self, device, action):
        """Retain each IPv4 network boot record, even when its MAC is unreported."""
        import re
        from nodetools_runtime.subjects import boot_nics

        base = netboot.system_path(device) + "/BootOptions"
        lines = []
        for _, option in boot_nics.members(device, base, required=True):
            name = str(option.get("DisplayName") or "")
            path = str(option.get("UefiDevicePath") or "")
            if "PXEv4" not in name + path and not re.search(r"PXE.*IPv4", name + path, re.I):
                continue
            match = re.search(r"MAC\(([0-9a-fA-F]{12})(?:,|\))", path)
            if match:
                raw = match.group(1)
                address = ":".join(raw[i:i+2] for i in range(0, 12, 2))
            else:
                match = re.search(r"(?<![0-9a-fA-F])(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}(?![0-9a-fA-F])", name + " " + path)
                address = match.group().replace("-", ":") if match else "NA"
            reference = str(option.get("BootOptionReference") or option.get("Id") or "NA")
            row = "OS {} {} {}".format(reference, address, name)
            if path and path != name:
                row += " uefi=" + path
            lines.append("{}:{}".format(device.name, row))
        lines.extend(self.bmc_macs(device))
        return lines

    def bmc_macs(self, device):
        from nodetools_runtime.subjects import boot_nics

        manager = device.vars.get("manager_id") or "BMC_0"
        if "/" in manager or not local_link({"@odata.id": "/redfish/v1/Managers/" + manager}):
            raise CapUnsupported("invalid Redfish manager_id")
        path = f"/redfish/v1/Managers/{manager}/EthernetInterfaces"
        for uri, interface in boot_nics.members(device, path, required=True):
            ident = interface.get("Id") or uri.rsplit("/", 1)[-1]
            address = interface.get("MACAddress") or "NA"
            row = f"{device.name}:BMC {ident} {address}"
            for field, label in (("PermanentMACAddress", "permanent"), ("LinkStatus", "link"),
                                 ("SpeedMbps", "speed_mbps")):
                if interface.get(field) is not None:
                    row += f" {label}={interface[field]}"
            yield row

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
