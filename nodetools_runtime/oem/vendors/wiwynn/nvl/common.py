"""Wiwynn NVL compute trays."""

from nodetools_runtime.oem.redfish import ReadOnlyCompute


class WiwynnNvl(ReadOnlyCompute):
    """Use standard Redfish discovery for the currently supported reads."""

    name = "wiwynn"
    read_profile_required = True
