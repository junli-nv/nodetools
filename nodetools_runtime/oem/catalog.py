"""Vendor-first product registrations; directory placement does not certify support."""

NVL_ROLES = ("compute_tray", "nvswitch_tray", "powershelf")
ROLE_NAMES = {
    "compute": "compute_tray",
    "nvswitch": "nvswitch_tray",
    "powershelf": "powershelf",
}
COMPONENT_SUPPLIERS = frozenset(("delta", "liteon", "flex", "megmeet"))
VENDOR_NAMES = {"giga": "gigabyte", "gb200": "nvidia", "dgx": "nvidia"}


def build_vendor_catalog(legacy, platforms, shelves, generic_models, hgx_models):
    """Separate model registrations, legacy vendor fallbacks and unregistered roles."""
    vendors = {}

    def vendor(name):
        name = VENDOR_NAMES.get(name, name)
        return vendors.setdefault(name, {
            "generic": {},
            "hgx": {},
            "hgx_fallback": None,
            "nvl": {},
            "nvl_fallbacks": {},
        })

    def nvl(name):
        result = vendor(name)
        for generation in ("gb200", "gb300"):
            result["nvl"].setdefault(generation, dict.fromkeys(NVL_ROLES))
        return result

    for name, adapter in legacy.items():
        if name == "ami":
            continue  # A firmware fallback, not a machine vendor.
        if adapter.family == "nvl":
            nvl(name)["nvl_fallbacks"]["compute_tray"] = adapter
        else:
            vendor(name)["hgx_fallback"] = adapter

    for (platform, name, role, generation), adapter in platforms.items():
        if name in COMPONENT_SUPPLIERS:
            continue  # Component identities are not independent NVL system products.
        if platform == "nvl":
            result = nvl(name)
            slot = ROLE_NAMES[role]
            if generation is None:
                result["nvl_fallbacks"][slot] = adapter
            else:
                roles = result["nvl"].setdefault(generation, dict.fromkeys(NVL_ROLES))
                roles[slot] = adapter
        else:
            vendor(name)["hgx"].setdefault(generation, {})[role] = adapter

    for (name, model), adapter in generic_models.items():
        vendor(name)["generic"][model] = adapter
    for (name, model), adapter in hgx_models.items():
        vendor(name)["hgx"].setdefault("models", {})[model] = adapter
    return vendors


def nvl_registration(vendors, name, generation, role):
    """Return the registered role and scope before applying hardware identity checks."""
    name = VENDOR_NAMES.get(name, name)
    data = vendors.get(name, {})
    slot = ROLE_NAMES.get(role, role)
    if slot not in NVL_ROLES:
        return None, "unregistered"
    adapter = data.get("nvl", {}).get(generation, {}).get(slot)
    if adapter is not None:
        from .product_roles import NvlProductRole
        return adapter, "product-component" if (isinstance(adapter, NvlProductRole) or getattr(adapter, "role", None) == "powershelf") else "model-registration"
    adapter = data.get("nvl_fallbacks", {}).get(slot)
    if adapter is not None:
        return adapter, "vendor-fallback"
    return None, "unregistered"
