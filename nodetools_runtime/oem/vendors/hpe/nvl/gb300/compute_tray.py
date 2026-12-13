"""hpe gb300 compute_tray entrypoint."""

from nodetools_runtime.oem.vendors.hpe.nvl.common import HpeNvl


class HpeGb300(HpeNvl):
    """HPE GB300 entrypoint; capability evidence remains model/firmware scoped."""




ADAPTER_CLASS = HpeGb300
REGISTRATION_SCOPE = 'model-registration'
