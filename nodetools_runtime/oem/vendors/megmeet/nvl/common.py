"""Megmeet NVL power shelves."""

from nodetools_runtime.oem.redfish import RedfishDiscovery


class MegmeetPowerShelf(RedfishDiscovery):
    """Use standard Redfish discovery for the currently supported reads."""

    name = "megmeet"


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.nvl.megmeet', ('MegmeetPowerShelf',), alias=True)
