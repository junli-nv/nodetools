"""Existing kaytus gb200 compute_tray compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.kaytus.nvl.common import KaytusNvl

ADAPTER_CLASS = KaytusNvl
REGISTRATION_SCOPE = 'vendor-fallback'
