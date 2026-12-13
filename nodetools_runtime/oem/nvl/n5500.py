"""Compatibility alias; implementation lives under the vendor/protocol tree."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module('nodetools_runtime.oem.vendors.nvidia.nvl.gb300.nvswitch_tray')
