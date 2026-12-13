"""Existing nvidia gb300 compute_tray compatibility entrypoint; not hardware certification."""

from nodetools_runtime.oem.vendors.nvidia.nvl.common import NvidiaNvl

ADAPTER_CLASS = NvidiaNvl
REGISTRATION_SCOPE = 'vendor-fallback'
