"""Existing wistron gb200 compute_tray compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.wistron.nvl.common import Wistron

ADAPTER_CLASS = Wistron
REGISTRATION_SCOPE = 'vendor-fallback'
