"""Gigabyte B300 FSC controls from the operator-provided RD procedure."""
from nodetools_runtime.core.fan_profiles import Profile
from .. import Gigabyte

_FAN_PROFILE = Profile(
    name="gigabyte-b300-hgx", match=(),
    actions={
        "auto": ((0x2e, 0x10, 0x0a, 0x3c, 0x00, 0x40, 0x00, 0x00, 0x00),),
        "max": ((0x2e, 0x10, 0x0a, 0x3c, 0x00, 0x40, 0x01, 0xff, 0xff),),
    },
    ipmi_timeout=8, ipmi_retries=1,
)


class GigabyteB300(Gigabyte):
    name = "gigabyte"
    inventory_fixed_caps = ()
    fan_profile = "gigabyte-b300-hgx"
    fan_actions = ("auto", "max")

    def fan_control_profile(self):
        return _FAN_PROFILE
