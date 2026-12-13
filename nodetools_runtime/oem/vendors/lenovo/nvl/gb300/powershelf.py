"""Product-owned lenovo GB300 powershelf; select the actual component OEM."""

from nodetools_runtime.oem.product_roles import NvlProductRole
from nodetools_runtime.oem.protocols.delta.gb300 import DeltaPowerShelfGb300
from nodetools_runtime.oem.protocols.liteon import LiteOnPowerShelf
from nodetools_runtime.oem.protocols.flex import FlexPowerShelf
from nodetools_runtime.oem.protocols.megmeet import MegmeetPowerShelf

ROLE = NvlProductRole('lenovo', 'powershelf', {"delta": DeltaPowerShelfGb300(), "liteon": LiteOnPowerShelf(), "flex": FlexPowerShelf(), "megmeet": MegmeetPowerShelf()}, ('operator-confirmed prior GB300 validation; detailed association recovery pending',), historical_validation="operator-confirmed")
