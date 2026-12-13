"""HPE GB200 and GB300 NVL compute trays."""

from nodetools_runtime.oem.redfish import ReadOnlyCompute


class HpeNvl(ReadOnlyCompute):
    def __init__(self):
        super().__init__(name="hpe", system_id="System_0")


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.nvl.hpe', ('HpeNvl',), alias=True)
