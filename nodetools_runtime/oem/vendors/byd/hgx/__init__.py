"""BYD tray."""

from nodetools_runtime.fan_profiles import Profile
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
        return self._system_macs(device, "Self")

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
        from nodetools_runtime.subjects import firmware, boot_nics
        from nodetools_runtime.errors import TransportError
        manager = device.vars.get("manager_id") or "Self"
        base = firmware.link("/redfish/v1/Managers/" + manager + "/EthernetInterfaces")
        lines = []
        for path, row in firmware.collection(device, base, required=True):
            address = row.get("MACAddress")
            if not boot_nics.mac(address):
                raise TransportError("invalid BMC MAC address at " + path)
            lines.append(self._label(device, str(row.get("Id") or path.rsplit("/", 1)[-1])
                                     + "\t" + address))
        return lines
