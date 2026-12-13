"""Existing wiwynn gb300 compute_tray compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.wiwynn.nvl.common import WiwynnNvl

ADAPTER_CLASS = WiwynnNvl
REGISTRATION_SCOPE = 'vendor-fallback'
