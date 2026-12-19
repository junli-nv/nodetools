"""NVIDIA DGX (HGX) system."""

from nodetools_runtime.core.fan_profiles import Profile
import json

from nodetools_runtime.subjects import common
from nodetools_runtime.oem.base import FIRMWARE
from nodetools_runtime.oem.base import Oem
from nodetools_runtime.oem.base import _body_lines
from nodetools_runtime.oem.vendors.ami.media import AmiVirtualMedia
from nodetools_runtime.oem.base import _jq_r

_BIOS = "/redfish/v1/Systems/DGX/LogServices/BIOS"
_HGX = "/redfish/v1/Systems/HGX_Baseboard_0/LogServices/EventLog"
_AC_CYCLE = "/redfish/v1/Chassis/BMC/Actions/Oem/NvidiaChassis.AuxPowerReset"


_FAN_PROFILE = Profile(
    name='dgx-hgx', match=(),
    actions={'auto': ((60, 115, 0),), 'max': ((60, 115, 1), (60, 116, 100))},
    ipmi_timeout=8, ipmi_retries=1,
)


class DgxRedfish(AmiVirtualMedia, Oem):
    name = "dgx"
    family = "hgx"
    fan_profile = "dgx-hgx"
    fan_chassis = ("DGX", "1")
    fan_read_ipmi = True
    inventory_fixed_caps = ("fan", "psu")
    psu_read_endpoint = ("DGX", "modern")
    monitor_preferred_chassis = "DGX"

    read_system_id = "DGX"
    bootorder_system = "DGX"
    bios_system = "DGX"
    bootorder_quoted = False
    bootorder_sep = ","
    bootorder_expand = False

    _BIOS_EXCLUDES = ("BootOrder", "MAPIDS", "RFServiceIp", "UefiPriorities")

    def fan_control_profile(self):
        return _FAN_PROFILE

    def bmc_account(self, device, operation, name=None, value=None):
        from .accounts import account
        return account(self, device, operation, name, value)

    def sensor_report(self, device):
        from .telemetry import read
        return read(self, device)

    def macs(self, device, action):
        from nodetools_runtime.subjects import firmware
        from nodetools_runtime.oem.base import _jq_r
        system = device.vars.get("system_id") or 'DGX'
        base = firmware.link("/redfish/v1/Systems/" + system + "/EthernetInterfaces")
        lines = [self._label(device, "	".join(_jq_r(row.get(key)) for key in
                 ("Id", "MACAddress", "UefiDevicePath")))
                 for _, row in firmware.collection(device, base, required=True)]
        return lines + self.bmc_macs(device)

    def bios(self, device, action):
        rows = self._bios_rows(device, self._BIOS_EXCLUDES, sort=True)
        return [self._label(device, row) for row in rows]


    def _reseat(self, device):
        """func-dgx.sh ``power_ac_cycle``: ``Chassis/BMC`` AuxPowerReset with
        ``AuxPowerCycleForce`` (the DGX variant of the GBXX aux power cycle)."""
        device.redfish.set_deadline(None)
        _, body = common.post(device, _AC_CYCLE, {"ResetType": "AuxPowerCycleForce"})
        return [self._label(device, line) for line in _body_lines(body, pretty=True)]

    def eventlog(self, device, action):
        if action == "clear":
            lines = []
            for label, base in (("BMC", _BIOS), ("HMC", _HGX)):
                text = self._clear_one(device, base + "/Actions/LogService.ClearLog")
                if text:
                    lines.append("{}[{}]: {}".format(device.name, label, text))
            return lines
        lines = []
        if action in ("status", "bmc"):
            lines.extend(
                "{}[BMC]: {}".format(device.name, line)
                for line in common.log_lines(device, _BIOS + "/Entries", sep=" ")
            )
        if action in ("status", "hmc"):
            lines.extend(
                "{}[HMC]: {}".format(device.name, line)
                for line in common.log_lines(device, _HGX + "/Entries", sep=" ")
            )
        return lines

    def firmware_inventory(self, device):
        data = common.resource(device, FIRMWARE, required=True)
        ami = (data.get("Oem") or {}).get("Ami") or {}
        rows = [
            "{},{}".format(item.get("Name", ""), item.get("Version", ""))
            for item in ami.get("FirmwareInventory") or []
        ]
        return ["{}: {}".format(device.name, row) for row in rows]

    def bmc_macs(self, device):
        """Render every manager interface using this OEM's legacy fields."""
        from nodetools_runtime.subjects import firmware
        manager = device.vars.get("manager_id") or 'BMC'
        base = firmware.link("/redfish/v1/Managers/" + manager + "/EthernetInterfaces")
        from nodetools_runtime.oem.base import _jq_r
        return [self._label(device, '\t'.join(_jq_r(row.get(key)) for key in ('Id', 'PermanentMACAddress')))
                for _, row in firmware.collection(device, base, required=True)]


class Dgx(DgxRedfish):
    """Legacy vendor entrypoint; model layouts live in sibling adapters."""


class DgxBlackwell(DgxRedfish):
    def _boot_order(self, device, quoted=False):
        system = "/redfish/v1/Systems/DGX"
        active = common.resource(device, system + "?$select=Boot/BootOrder")
        order = (active.get("Boot") or {}).get("BootOrder")
        if order is None:
            settings = common.resource(device, system + "/SD", required=True)
            order = (settings.get("Boot") or {}).get("BootOrder")
        return [json.dumps(item) if quoted else _jq_r(item) for item in order or []]
