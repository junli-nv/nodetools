"""Existing flex gb200 powershelf compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.flex.nvl.common import FlexPowerShelf

ADAPTER_CLASS = FlexPowerShelf
REGISTRATION_SCOPE = 'vendor-fallback'
