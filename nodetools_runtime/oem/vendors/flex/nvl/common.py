"""Flex NVL power shelves."""

from nodetools_runtime.oem.redfish import RedfishDiscovery


class FlexPowerShelf(RedfishDiscovery):
    """Use standard Redfish discovery for the currently supported reads."""

    name = "flex"
