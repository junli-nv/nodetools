"""KAYTUS NVL compute trays."""

from nodetools_runtime.oem.redfish import ReadOnlyCompute


class KaytusNvl(ReadOnlyCompute):
    """Use standard Redfish discovery for the currently supported reads."""

    name = "kaytus"
    read_profile_required = True


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.nvl.kaytus', ('KaytusNvl',), alias=True)
