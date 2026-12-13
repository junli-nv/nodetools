"""Supermicro NVL compute trays."""

from nodetools_runtime.oem.reading_layouts import SMC_GB300
from nodetools_runtime.oem.fixed_reads import FixedManagementReads
from nodetools_runtime.oem.redfish import ReadOnlyCompute


class SmcNvl(ReadOnlyCompute):
    """Fallback for Supermicro NVL generations without verified fixed interfaces."""

    name = "smc"
    read_profile_required = True

    def firmware_collection_page_size(self):
        return getattr(self, "firmware_page_size", 16)

    def netboot_fixed_order(self, device, path):
        from nodetools_runtime.oem.vendors.smc import netboot
        return netboot.fixed_order(device, path)

    def netboot_plan(self, device, path, system, fixed, options, adapters, filters, family, action, names):
        from nodetools_runtime.oem.vendors.smc import netboot
        return netboot.plan(device, path, system, fixed, options, adapters, filters, family, action, names)
