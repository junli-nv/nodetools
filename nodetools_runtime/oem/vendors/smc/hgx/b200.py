"""SYS-822GS-NBRT endpoints observed on the HGX B200 host."""

import re

from nodetools_runtime.subjects import boot_nics, common, firmware
from .models import SmcRedfish, _MAC_FIELDS
from nodetools_runtime.oem.base import _jq_r


class SmcB200(SmcRedfish):
    inventory_fixed_caps = (*SmcRedfish.inventory_fixed_caps, "temp", "inlet", "monitor")
    temp_read_chassis = "1"
    read_system_id = "1"
    read_manager_id = "1"
    read_chassis_id = "1"
    read_management_fixed = True
    read_firmware_path = "/redfish/v1/UpdateService/FirmwareInventory"
    gpu_inventory_systems = ("HGX_Baseboard_0",)
    hardware_inventory_workers = 4
    hardware_inventory_dynamic = True

    @staticmethod
    def adapter_slot(adapter):
        values = set()
        for controller in adapter.get("Controllers") or []:
            location = controller.get("Location") or {}
            part = location.get("PartLocation") or {}
            if part.get("LocationType") == "Slot":
                label = part.get("ServiceLabel")
                match = re.fullmatch(r"System Slot (\d+)", str(label or ""))
                if match:
                    values.add(match[1])
        return next(iter(values)) if len(values) == 1 else None

    def eventlog(self, device, action):
        if action == "clear":
            return super().eventlog(device, action)
        system = device.vars.get("system_id") or self.read_system_id
        manager = device.vars.get("manager_id") or self.read_manager_id
        paths = {
            "bmc": f"/redfish/v1/Managers/{manager}/LogServices/Log1",
            "hmc": "/redfish/v1/Managers/HGX_BMC_0/LogServices/EventLog",
        }
        path = paths.get(action, f"/redfish/v1/Systems/{system}/LogServices/Log1")
        lines = common.log_lines(device, path + "/Entries", sep=" ", page_size=256)
        return [self._label(device, line) for line in lines]

    def boot_inventory(self, device, system, chassis, items):
        result = boot_nics.inventory(device, system, chassis)
        candidates = {}
        for _, item in items:
            text = str(item.get("DisplayName") or "")
            address = re.search(r"MAC[:(]\s*([0-9a-f:-]{12,17})", text, re.I)
            position = re.search(r"\(B(\d+)/D(\d+)/F([0-7])\)", text)
            key = boot_nics.mac(address[1]) if address else None
            if key and position:
                bus, slot, function = map(int, position.groups())
                if bus <= 255 and slot <= 31:
                    candidates.setdefault(key, set()).add(f"{bus:02x}:{slot:02x}.{function}")
        for key, values in candidates.items():
            if len(values) == 1 and key in result and not result[key].get("pci"):
                result[key]["pci"] = next(iter(values))
        return result

    def macs(self, device, action):
        system_id = device.vars.get("system_id") or self.read_system_id
        manager_id = device.vars.get("manager_id") or self.read_manager_id
        path = "/redfish/v1/Systems/" + system_id
        system = common.resource(device, path, required=True)
        items = list(boot_nics.members(device, path + "/BootOptions", required=True))
        chassis = "/redfish/v1/Chassis/" + (device.vars.get("chassis_id") or self.read_chassis_id)
        mapping = self.boot_inventory(device, system, chassis, items)
        lines = []
        for root, source in ((path, "host"), ("/redfish/v1/Managers/" + manager_id, "bmc")):
            base = root + "/EthernetInterfaces"
            for _, row in firmware.collection(device, base, required=True, expand=source == "host"):
                fields = mapping.get(boot_nics.mac(row.get("MACAddress")), {}) if source == "host" else {}
                scope = "virtual" if row.get("Id") in ("ToHost", "ToManager") else source
                values = ",".join(_jq_r(row.get(key)) for key in _MAC_FIELDS)
                detail = ",".join(f"{key}={fields.get(key) or '-'}" for key in ("model", "slot", "port", "pci"))
                lines.append(self._label(device, values + "," + detail + ",source=" + scope))
        return lines
