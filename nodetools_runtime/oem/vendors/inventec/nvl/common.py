"""Inventec HCR7-A6-C tray."""

from nodetools_runtime.oem.vendors.ami.media import AmiVirtualMedia
from nodetools_runtime.oem.vendors.nvidia.nvl.tray import GbTray


class Inventec(AmiVirtualMedia, GbTray):
    name = "inventec"
    family = "nvl"
    fan_chassis = ("Chassis_0",)
