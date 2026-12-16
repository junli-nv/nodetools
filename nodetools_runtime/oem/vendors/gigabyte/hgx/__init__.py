"""Gigabyte HGX reads; controls are selected by supported GPU model."""

import re
import math

from nodetools_runtime.subjects import common, firmware
from nodetools_runtime.errors import NodetoolsError
from nodetools_runtime.oem.base import Oem
from nodetools_runtime.oem.vendors.ami.media import AmiVirtualMedia
from nodetools_runtime.oem.base import firmware_name_lines

_EVENT_TYPE = re.compile(r"Event.*Event_Type")


class Gigabyte(AmiVirtualMedia, Oem):
    name = "giga"
    family = "hgx"
    fan_actions = ()
    fan_chassis = ("1", "Chassis_0")
    inventory_fixed_caps = ("fan", "psu")
    psu_read_endpoint = ("1", "both")
    monitor_preferred_chassis = "1"
    monitor_power_control = "Total_Power"

    bootorder_system = "1"
    bios_system = "1"
    bootorder_quoted = False
    bootorder_sep = ","
    bootorder_expand = False

    _BIOS_EXCLUDES = (
        "BootOption",
        "SETUP",
        "MapIDlist",
        "LAN",
        "IPaddress",
        "IPMaskaddress",
        "AMIVirtual",
    )

    def _boot_system_path(self, device):
        return common.system_path(device, device.vars.get("system_id") or "1")

    def bios_path(self, device):
        return self._boot_system_path(device) + "/Bios"

    def _boot_order(self, device, quoted=False):
        data = common.resource(device, self._boot_system_path(device), required=True)
        return list((data.get("Boot") or {}).get("BootOrder") or [])

    def macs(self, device, action):
        from nodetools_runtime.subjects import firmware
        from nodetools_runtime.oem.base import _jq_r
        base = self._boot_system_path(device) + "/EthernetInterfaces"
        lines = [self._label(device, "	".join(_jq_r(row.get(key)) for key in
                 ("Id", "MACAddress", "UefiDevicePath")))
                 for _, row in firmware.collection(device, base, required=True)]
        return lines + self.bmc_macs(device)

    def monitor_power_fallback(self, device):
        if not device.ipmi or any(device.vars.get(key) for key in
                                  ("system_id", "manager_id", "chassis_id")):
            return []
        try:
            text = device.ipmi.run("sdr", "get", "SYS_POWER")
        except NodetoolsError:
            return []
        match = re.search(r"(?im)^\s*Sensor Reading\s*:\s*([0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)(?:\s+\(\+/-\s*[0-9]+(?:\.[0-9]+)?\))?\s+Watts?\b", text)
        if not match:
            return []
        watts = float(match.group(1))
        if not math.isfinite(watts):
            return []
        return [dict(id="SYS_POWER", name="System Power", kind="node_power",
                     value=watts, unit="W", health="Unknown", estimated=False,
                     source="ipmi:sdr get SYS_POWER")]


    def bios(self, device, action):
        rows = self._bios_rows(device, self._BIOS_EXCLUDES, sort=True)
        return [self._label(device, row) for row in rows]


    def eventlog(self, device, action):
        manager = device.vars.get("manager_id") or "1"
        base = firmware.link("/redfish/v1/Managers/" + manager + "/LogServices/SEL")
        if action == "clear":
            lines = []
            text = self._clear_one(device, base + "/Actions/LogService.ClearLog")
            if text:
                lines.append("{}: {}".format(device.name, text))
            text = self._sel_clear(device) if not device.vars.get("manager_id") else ""
            if text:
                lines.append("{}: {}".format(device.name, text))
            return lines
        lines = common.log_lines(device, base + "/Entries", sep=" ")
        return [
            "{}: {}".format(device.name, _EVENT_TYPE.sub("Event_Type", line))
            for line in lines
        ]

    def firmware_inventory(self, device):
        return [
            "{}: {}".format(device.name, row) for row in firmware_name_lines(device)
        ]

    def bmc_macs(self, device):
        """Render every manager interface using this OEM's legacy fields."""
        from nodetools_runtime.subjects import firmware
        manager = device.vars.get("manager_id") or '1'
        base = firmware.link("/redfish/v1/Managers/" + manager + "/EthernetInterfaces")
        from nodetools_runtime.oem.base import _jq_r
        return [self._label(device, '\t'.join(_jq_r(row.get(key)) for key in ('Id', 'MACAddress')))
                for _, row in firmware.collection(device, base, required=True)]

    def fan_read(self, device):
        from nodetools_runtime.oem.vendors.gigabyte.fan import read
        return read(device)
