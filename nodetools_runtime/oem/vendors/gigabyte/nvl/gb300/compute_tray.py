"""Gigabyte GB300 compute tray; NVIDIA NVL behavior with OEM fan control."""
from nodetools_runtime.core.fan_profiles import Profile
from nodetools_runtime.subjects import netboot
from nodetools_runtime.oem.vendors.nvidia.nvl.common import NvidiaNvl

_FAN_PROFILE = Profile(
    name="gigabyte-gb300-nvl", match=(),
    actions={
        "auto": ((0x2e, 0x10, 0x0a, 0x3c, 0x00, 0x40, 0x00, 0x00, 0x00),),
        "max": ((0x2e, 0x10, 0x0a, 0x3c, 0x00, 0x40, 0x01, 0xff, 0xff),),
    },
    ipmi_timeout=8, ipmi_retries=1,
)


class GigabyteGb300(NvidiaNvl):
    name = "gigabyte"
    system_id = "System_0"
    bootorder_system = system_id
    bios_system = system_id
    fan_profile = "gigabyte-gb300-nvl"
    legacy_infrastructure = False

    def bios_path(self, device):
        return netboot.system_path(device) + "/Bios"

    def fan_control_profile(self):
        return _FAN_PROFILE

    def fan_read(self, device):
        from nodetools_runtime.oem.vendors.gigabyte.fan import read
        return read(device)


ADAPTER_CLASS = GigabyteGb300
REGISTRATION_SCOPE = "model-registration"
