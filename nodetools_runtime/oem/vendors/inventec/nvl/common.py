"""Inventec HCR7-A6-C tray."""

from nodetools_runtime.oem.base import Oem


class Inventec(Oem):
    name = "inventec"
    family = "nvl"
    fan_chassis = ("Chassis_0",)
