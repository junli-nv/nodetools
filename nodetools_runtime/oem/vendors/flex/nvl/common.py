"""Flex NVL power shelves."""

from nodetools_runtime.oem.redfish import RedfishDiscovery


class FlexPowerShelf(RedfishDiscovery):
    """Use standard Redfish discovery for the currently supported reads."""

    name = "flex"


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.nvl.flex', ('FlexPowerShelf',), alias=True)
