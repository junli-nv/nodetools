"""Existing dell gb200 compute_tray compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.dell.nvl.common import DellNvl

ADAPTER_CLASS = DellNvl
REGISTRATION_SCOPE = 'vendor-fallback'
