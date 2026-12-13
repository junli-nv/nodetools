"""Product-owned wistron GB300 powershelf; select the actual component OEM."""

from nodetools_runtime.oem.product_roles import NvlProductRole
from nodetools_runtime.oem.protocols.delta.gb300 import DeltaPowerShelfGb300

ROLE = NvlProductRole('wistron', 'powershelf', {"delta": DeltaPowerShelfGb300()}, ('docs/DEVELOPMENT.md', 'inventory.nvl.example.ini'), historical_validation="operator-confirmed")
