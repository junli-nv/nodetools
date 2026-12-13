"""Existing inventec gb300 compute_tray compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.inventec.nvl.common import Inventec

ADAPTER_CLASS = Inventec
REGISTRATION_SCOPE = 'vendor-fallback'
