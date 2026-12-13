"""hpe gb200 compute_tray entrypoint."""

from nodetools_runtime.oem.vendors.hpe.nvl.common import HpeNvl


class HpeGb200(HpeNvl):
    """HPE GB200 entrypoint; capability evidence remains model/firmware scoped."""




ADAPTER_CLASS = HpeGb200
REGISTRATION_SCOPE = 'model-registration'
