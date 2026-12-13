"""Supermicro NVL compute trays."""

from nodetools_runtime.oem.reading_layouts import SMC_GB300
from nodetools_runtime.oem.fixed_reads import FixedManagementReads
from nodetools_runtime.oem.redfish import ReadOnlyCompute


class SmcNvl(ReadOnlyCompute):
    """Fallback for Supermicro NVL generations without verified fixed interfaces."""

    name = "smc"
    read_profile_required = True


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.nvl.smc', ('SmcNvl',), alias=True)
