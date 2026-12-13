"""hpe gb300 compute_tray entrypoint."""

from nodetools_runtime.oem.vendors.hpe.nvl.common import HpeNvl


class HpeGb300(HpeNvl):
    """HPE GB300 entrypoint; capability evidence remains model/firmware scoped."""



from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.nvl.hpe', ('HpeGb300',), alias=False)

ADAPTER_CLASS = HpeGb300
REGISTRATION_SCOPE = 'model-registration'
