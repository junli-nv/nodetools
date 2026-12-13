"""Existing megmeet gb300 powershelf compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.megmeet.nvl.common import MegmeetPowerShelf

ADAPTER_CLASS = MegmeetPowerShelf
REGISTRATION_SCOPE = 'vendor-fallback'
