"""hpe gb200 compute_tray entrypoint."""

from nodetools_runtime.oem.vendors.hpe.nvl.common import HpeNvl


class HpeGb200(HpeNvl):
    """HPE GB200 entrypoint; capability evidence remains model/firmware scoped."""



from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.nvl.hpe', ('HpeGb200',), alias=False)

ADAPTER_CLASS = HpeGb200
REGISTRATION_SCOPE = 'model-registration'
