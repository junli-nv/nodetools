"""Existing smc gb200 compute_tray compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.smc.nvl.common import SmcNvl

ADAPTER_CLASS = SmcNvl
REGISTRATION_SCOPE = 'vendor-fallback'
