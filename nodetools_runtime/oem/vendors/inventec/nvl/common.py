"""Inventec HCR7-A6-C tray."""

from nodetools_runtime.oem.base import Oem


class Inventec(Oem):
    name = "inventec"
    family = "nvl"
    fan_chassis = ("Chassis_0",)


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.nvl.inventec', ('Inventec',), alias=True)
