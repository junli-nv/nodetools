"""Product-owned wistron GB300 nvswitch_tray; select the actual component OEM."""

from nodetools_runtime.oem.product_roles import NvlProductRole
from nodetools_runtime.oem.vendors.nvidia.nvl.gb300.nvswitch_tray import NvidiaN5500

ROLE = NvlProductRole('wistron', 'nvswitch_tray', {"nvidia": NvidiaN5500()}, ('docs/DEVELOPMENT.md', 'inventory.example.ini'), historical_validation="operator-confirmed")

ROLE.certified_supplier = "nvidia"
