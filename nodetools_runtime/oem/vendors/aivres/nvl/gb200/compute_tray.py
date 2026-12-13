"""Existing aivres gb200 compute_tray compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.aivres.nvl.common import AivresNvl

ADAPTER_CLASS = AivresNvl
REGISTRATION_SCOPE = 'vendor-fallback'
