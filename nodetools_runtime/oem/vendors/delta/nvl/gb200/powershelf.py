"""Existing delta gb200 powershelf compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.delta.nvl.common import DeltaPowerShelf

ADAPTER_CLASS = DeltaPowerShelf
REGISTRATION_SCOPE = 'vendor-fallback'
