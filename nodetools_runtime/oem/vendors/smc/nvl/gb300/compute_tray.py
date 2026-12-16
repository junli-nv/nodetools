"""smc gb300 compute_tray entrypoint."""

import csv
import io
import re

from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.oem.base import _jq_r
from nodetools_runtime.subjects import boot_nics, common
from nodetools_runtime.oem.vendors.smc.nvl.common import FixedManagementReads, SMC_GB300, SmcNvl


def _csv_record(values):
    output = io.StringIO()
    csv.writer(output, lineterminator="").writerow(_jq_r(value) for value in values)
    return output.getvalue()


class SmcGb300(FixedManagementReads, SmcNvl):
    """GB NVL / GB300, BMC 70.02.02.01: two tray DC inputs, not shelf AC PSUs."""

    inventory_fixed_caps = ("psu", "fan", "temp", "inlet", "monitor")
    # Numeric $top/$skip returns inconsistent counts on this layout.
    firmware_page_size = None
    read_system_id = "System_0"
    read_manager_id = "BMC_0"
    read_chassis_id = "Chassis_0"
    bootorder_system = "System_0"
    gpu_reports_module_serials = True
    gpu_inventory_systems = ("HGX_Baseboard_0",)
    probe_fixed_boot_order = False
    macs_from_boot_options = True
    read_nic_inventory = False
    network_inventory_chassis = (
        "IO_Board_0", "IO_Board_1", "Riser_Slot1_BlueField_3_Card",
    )
    inlet_sensor = ("Chassis_0", "Chassis_0_Front_IO_Temp_0")
    monitor_chassis = "Chassis_0"
    monitor_power_unit = "W"
    monitor_power_sensor = "Chassis_0_TotalHSC_Power_0"
    read_log_paths = {
        "status": (("Systems", "system_id", "System_0"), "/LogServices/EventLog/Entries"),
        "bmc": (("Managers", "manager_id", "BMC_0"), "/LogServices/EventLog/Entries"),
        "hmc": (("Managers", "hmc_manager_id", "HGX_BMC_0"), "/LogServices/EventLog/Entries"),
    }
    direct_read_sets = SMC_GB300
    psu_read_sensors = (
        ("PDB_0", "PDB_0_HSC_0_Pwr_0", "HSC0"),
        ("PDB_0", "PDB_0_HSC_1_Pwr_0", "HSC1"),
    )

    def macs(self, device, action):
        system = common.system_path(device, device.vars.get("system_id") or self.read_system_id)
        lines = []
        for _, option in boot_nics.members(device, system + "/BootOptions", required=True):
            name = str(option.get("DisplayName") or "")
            path = str(option.get("UefiDevicePath") or "")
            if "PXEv4" not in name + path and not re.search(r"PXE.*IPv4", name + path, re.I):
                continue
            match = re.search(r"MAC\(([0-9a-fA-F]{12})(?:,|\))", path, re.I)
            if match:
                raw = match.group(1)
                address = ":".join(raw[i:i+2] for i in range(0, 12, 2))
            else:
                match = re.search(r"(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}", name + " " + path)
                address = match.group().replace("-", ":") if match else None
            location = re.search(r"\((S\d+/B\d+/D\d+/F\d+)\)", name, re.I)
            values = ("OS", option.get("BootOptionReference") or option.get("Id"),
                      address, location.group(1) if location else None,
                      option.get("DisplayName"), option.get("UefiDevicePath"))
            lines.append(self._label(device, _csv_record(values)))
        lines.extend(self.bmc_macs(device))
        return lines

    def bmc_macs(self, device):
        manager = device.vars.get("manager_id") or self.read_manager_id
        path = f"/redfish/v1/Managers/{manager}/EthernetInterfaces"
        return [
            self._label(device, _csv_record(("BMC", item.get("Id") or uri.rsplit("/", 1)[-1],
                                             item.get("MACAddress"))))
            for uri, item in boot_nics.members(device, path, required=True)
        ]

    def bootorder(self, device, action):
        system = common.system_path(device, device.vars.get("system_id") or self.read_system_id)
        data = common.resource(device, system, required=True)
        order = (data.get("Boot") or {}).get("BootOrder")
        if not isinstance(order, list):
            raise CapUnsupported("BMC did not report the active boot order")
        entries = {row.get("BootOptionReference") or row.get("Id"): row
                   for _, row in boot_nics.members(device, system + "/BootOptions", required=True)}
        lines = []
        for reference in order:
            row = entries.get(reference) or {}
            lines.append(self._label(device, _csv_record(
                (reference, row.get("DisplayName"), row.get("UefiDevicePath")))))
        return lines

    def __init__(self):
        super().__init__(name="smc", system_id="System_0")




ADAPTER_CLASS = SmcGb300
REGISTRATION_SCOPE = 'model-registration'
