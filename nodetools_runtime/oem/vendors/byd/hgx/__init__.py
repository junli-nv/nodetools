"""BYD tray."""

from nodetools_runtime.core.fan_profiles import Profile
from nodetools_runtime.oem.vendors.ami.media import AmiVirtualMedia
from nodetools_runtime.oem.base import Oem


_FAN_PROFILE = Profile(
    name='byd-hgx', match=(),
    actions={
        'auto': (
            (0x3c, 0x06, 0x00,),
            (0x3c, 0x07,),
            (0x3c, 0x05, 0xff,),
        ),
        'max': (
            (0x3c, 0x06, 0x01,),
            (0x3c, 0x03, 0xff, 0x64,),
            (0x3c, 0x07,),
            (0x3c, 0x05, 0xff,),
        ),
    },
    ipmi_timeout=8, ipmi_retries=1,
)


class Byd(AmiVirtualMedia, Oem):
    name = "byd"
    family = "hgx"
    fan_profile = "byd-hgx"
    fan_chassis = ("1", "Chassis_0")
    fan_read_ipmi = True
    inventory_fixed_caps = ("fan",)

    bootorder_system = "Self"
    bios_system = "Self"
    bootorder_quoted = False
    bootorder_sep = ","
    bootorder_expand = False

    _BIOS_EXCLUDES = ("SETUP006", "SETUP", "MAPIDS", "FBO")

    def fan_control_profile(self):
        return _FAN_PROFILE

    def macs(self, device, action):
        from nodetools_runtime.subjects import firmware
        from nodetools_runtime.oem.base import _jq_r
        system = device.vars.get("system_id") or 'Self'
        base = firmware.link("/redfish/v1/Systems/" + system + "/EthernetInterfaces")
        lines = [self._label(device, "	".join(_jq_r(row.get(key)) for key in
                 ("Id", "MACAddress", "UefiDevicePath")))
                 for _, row in firmware.collection(device, base, required=True)]
        return lines + self.bmc_macs(device)

    def bios(self, device, action):
        rows = self._bios_rows(device, self._BIOS_EXCLUDES, sort=True)
        return [self._label(device, row) for row in rows]


    # nodeeventlog.byd reads the IPMI SEL list.
    def eventlog(self, device, action):
        if action == "clear":
            text = self._sel_clear(device)
            return ["{}: {}".format(device.name, text)] if text else []
        return self._sel_lines(device)

    def bmc_macs(self, device):
        """Render every manager interface using this OEM's legacy fields."""
        from nodetools_runtime.subjects import firmware
        manager = device.vars.get("manager_id") or 'Self'
        base = firmware.link("/redfish/v1/Managers/" + manager + "/EthernetInterfaces")
        from nodetools_runtime.oem.base import _jq_r
        return [self._label(device, '\t'.join(_jq_r(row.get(key)) for key in ('Id', 'MACAddress')))
                for _, row in firmware.collection(device, base, required=True)]
