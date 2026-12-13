"""NVL product-owned component selection, separate from component supplier identity."""

from .catalog import ROLE_NAMES
from ..errors import CapUnsupported


class NvlProductRole:
    """A product role with explicit component choices, not inherited certification."""

    def __init__(self, product_vendor, role, adapters, association_sources=(), *, historical_validation):
        self.product_vendor = product_vendor
        self.generation = "gb300"
        self.role = role
        self.adapters = dict(adapters)
        self.association_sources = tuple(association_sources)
        self.historical_validation = historical_validation
        self.validation_scope = "previous role validation; capability certificates remain independent"

    def resolve(self, component_oem):
        adapter = self.adapters.get(component_oem)
        if adapter is None:
            raise CapUnsupported(
                f"{self.product_vendor} GB300 {self.role}: component OEM "
                f"{component_oem!r} has no registered implementation; "
                "use the component's actual identity")
        return adapter


def register_product_roles(vendors):
    from .vendors.wistron.nvl.gb300 import nvswitch_tray as ws, powershelf as wp
    from .vendors.lenovo.nvl.gb300 import nvswitch_tray as ls, powershelf as lp
    from .vendors.smc.nvl.gb300 import nvswitch_tray as ss, powershelf as sp
    for vendor, switch, shelf in (("wistron", ws, wp), ("lenovo", ls, lp), ("smc", ss, sp)):
        roles = vendors[vendor]["nvl"]["gb300"]
        roles["nvswitch_tray"] = switch.ROLE
        roles["powershelf"] = shelf


def for_product_component(vendors, product_vendor, generation, role, component_oem):
    slot = ROLE_NAMES.get(role, role)
    entry = vendors.get(product_vendor, {}).get("nvl", {}).get(generation, {}).get(slot)
    if not callable(getattr(entry, "resolve", None)):
        raise CapUnsupported(f"no component role registered for {product_vendor}/{generation}/{slot}")
    return entry.resolve(component_oem)
