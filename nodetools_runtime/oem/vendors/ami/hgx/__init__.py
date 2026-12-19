"""AMI MegaRAC generic."""

from nodetools_runtime.core.fan_profiles import Profile
import re

from nodetools_runtime.subjects import common
from nodetools_runtime.oem.base import Oem
from nodetools_runtime.oem.vendors.ami.media import AmiVirtualMedia
from nodetools_runtime.oem.base import firmware_name_lines

_SEL = "/redfish/v1/Managers/1/LogServices/SEL"
_EVENT_TYPE = re.compile(r"Event.*Event_Type")


_FAN_PROFILE = Profile(
    name='ami-hgx', match=(),
    actions={
        'auto': (
            (0x3a, 0x30, 0x01, 0x01,),
            (0x3a, 0x30, 0x06, 0x00,),
        ),
        'max': (
            (0x3a, 0x30, 0x01, 0x00,),
            (0x3a, 0x30, 0x02, 0xff, 0x64,),
            (0x3a, 0x30, 0x06, 0x00,),
        ),
    },
    ipmi_timeout=8, ipmi_retries=1,
)


class Ami(AmiVirtualMedia, Oem):
    vm_write_supported = True
    name = "ami"
    family = "hgx"
    fan_profile = "ami-hgx"
    fan_chassis = ("1", "Chassis_0")
    fan_read_ipmi = True
    inventory_fixed_caps = ("fan", "psu")
    psu_read_endpoint = ("1", "modern")
    monitor_preferred_chassis = "1"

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

    def fan_control_profile(self):
        return _FAN_PROFILE

    def macs(self, device, action):
        from nodetools_runtime.subjects import firmware
        from nodetools_runtime.oem.base import _jq_r
        system = device.vars.get("system_id") or '1'
        base = firmware.link("/redfish/v1/Systems/" + system + "/EthernetInterfaces")
        lines = [self._label(device, "	".join(_jq_r(row.get(key)) for key in
                 ("Id", "MACAddress", "UefiDevicePath")))
                 for _, row in firmware.collection(device, base, required=True)]
        return lines + self.bmc_macs(device)

    def bios(self, device, action):
        rows = self._bios_rows(device, self._BIOS_EXCLUDES, sort=True)
        return [self._label(device, row) for row in rows]


    def eventlog(self, device, action):
        if action == "clear":
            lines = []
            text = self._clear_one(device, _SEL + "/Actions/LogService.ClearLog")
            if text:
                lines.append("{}: {}".format(device.name, text))
            text = self._sel_clear(device)
            if text:
                lines.append("{}: {}".format(device.name, text))
            return lines
        lines = common.log_lines(device, _SEL + "/Entries", sep=" ")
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
