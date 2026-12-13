"""Existing liteon gb200 powershelf compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.liteon.nvl.gb300.powershelf import LiteOnPowerShelf

ADAPTER_CLASS = LiteOnPowerShelf
REGISTRATION_SCOPE = 'vendor-fallback'
