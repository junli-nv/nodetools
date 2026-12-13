"""Product-owned lenovo GB300 nvswitch_tray; select the actual component OEM."""

from nodetools_runtime.oem.product_roles import NvlProductRole
from nodetools_runtime.oem.vendors.nvidia.nvl.gb300.nvswitch_tray import NvidiaN5500

ROLE = NvlProductRole('lenovo', 'nvswitch_tray', {"nvidia": NvidiaN5500()}, ('operator-confirmed prior GB300 validation; detailed association recovery pending',), historical_validation="operator-confirmed")
