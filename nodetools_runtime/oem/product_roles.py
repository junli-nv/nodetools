"""NVL product-owned component selection, separate from component supplier identity."""

from .catalog import COMPONENT_SUPPLIERS, ROLE_NAMES, VENDOR_NAMES, nvl_registration
from nodetools_runtime.core import model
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


def check_nvl_identity(device, owner, generation):
    """Use live evidence only. Cached selections cannot prove hardware identity."""
    identity = getattr(device, "identity", None) or {}
    actual = str(identity.get("model") or "").strip().upper()
    detected = model._MODEL_GENERATIONS.get((owner, actual))
    generations = {prefix.lower() + number for prefix, number in model._GENERATION.findall(actual)}
    if detected:
        generations.add(detected)
    if generations - {generation}:
        raise CapUnsupported(f"{owner}/{generation}: conflicting hardware generation")
    if device.role == "compute":
        maker = model.classify({"manufacturer": identity.get("manufacturer")})
        if (maker not in ("unknown", "ami", "nvidia")
                and VENDOR_NAMES.get(maker, maker) != VENDOR_NAMES.get(owner, owner)):
            raise CapUnsupported(f"{owner}/{generation}: conflicting compute manufacturer")


def select_component(vendors, device, owner, generation, discovery):
    """Resolve only this product role using evidence already present on the device."""
    entry, scope = nvl_registration(vendors, owner, generation, device.role)
    if entry is None:
        return discovery
    identity = getattr(device, "identity", None) or {}
    candidates = set()
    for field in ("manufacturer", "model", "vendor"):
        value = str(identity.get(field) or "").strip().lower()
        detected = value if value in COMPONENT_SUPPLIERS else model.classify({field: value})
        if detected in COMPONENT_SUPPLIERS:
            candidates.add(detected)
    supplier = entry.name if scope == "model-registration" else getattr(entry, "certified_supplier", None)
    choices = {entry.name: entry} if scope == "model-registration" else entry.adapters
    product = str(identity.get("model") or "").strip().upper()
    for name, adapter in choices.items():
        matches = getattr(adapter, "matches_component", None)
        if matches and matches(product):
            candidates.add(name)
    if supplier:
        candidates.add(supplier)
    if len(candidates) > 1:
        raise CapUnsupported(f"{owner}/{generation}: conflicting component identities")
    if not candidates:
        return discovery
    return entry if scope == "model-registration" else entry.resolve(candidates.pop())
