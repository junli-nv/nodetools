"""Aivres NVL compute trays."""

from nodetools_runtime.oem.redfish import ReadOnlyCompute


class AivresNvl(ReadOnlyCompute):
    """Use standard Redfish discovery for the currently supported reads."""

    name = "aivres"
    read_profile_required = True


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.nvl.aivres', ('AivresNvl',), alias=True)
