"""Dell NVL compute via standard, discoverable Redfish resources."""

from nodetools_runtime.oem.redfish import ReadOnlyCompute


class DellNvl(ReadOnlyCompute):
    def __init__(self):
        super().__init__(name="dell")


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.nvl.dell', ('DellNvl',), alias=True)
