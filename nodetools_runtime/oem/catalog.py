"""Vendor-first product registrations; directory placement does not certify support."""

NVL_ROLES = ("compute_tray", "nvswitch_tray", "powershelf")
ROLE_NAMES = {
    "compute": "compute_tray",
    "nvswitch": "nvswitch_tray",
    "powershelf": "powershelf",
}
VENDOR_NAMES = {"giga": "gigabyte", "gb200": "nvidia", "dgx": "nvidia"}


def build_vendor_catalog(legacy, platforms, shelves, server_models, gpu_models):
    """Separate model registrations, legacy vendor fallbacks and unregistered roles."""
    vendors = {}

    def vendor(name):
        name = VENDOR_NAMES.get(name, name)
        return vendors.setdefault(name, {
            "server": {},
            "gpu": {},
            "gpu_fallback": None,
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
            continue  # A protocol fallback, not a machine vendor.
        if adapter.family == "nvl":
            nvl(name)["nvl_fallbacks"]["compute_tray"] = adapter
        else:
            vendor(name)["gpu_fallback"] = adapter

    for (platform, name, role, generation), adapter in platforms.items():
        if platform == "nvl":
            result = nvl(name)
            slot = ROLE_NAMES[role]
            if generation is None:
                result["nvl_fallbacks"][slot] = adapter
            else:
                roles = result["nvl"].setdefault(generation, dict.fromkeys(NVL_ROLES))
                roles[slot] = adapter
        else:
            vendor(name)["gpu"].setdefault(generation, {})[role] = adapter

    for (name, role), adapter in shelves.items():
        nvl(name)["nvl_fallbacks"][ROLE_NAMES[role]] = adapter
    for (name, model), adapter in server_models.items():
        vendor(name)["server"][model] = adapter
    for (name, model), adapter in gpu_models.items():
        vendor(name)["gpu"].setdefault("models", {})[model] = adapter
    return vendors


def nvl_registration(vendors, name, generation, role):
    """Inspect catalog scope; this is not a live device-model selector."""
    name = VENDOR_NAMES.get(name, name)
    data = vendors.get(name, {})
    slot = ROLE_NAMES.get(role, role)
    if slot not in NVL_ROLES:
        return None, "unregistered"
    adapter = data.get("nvl", {}).get(generation, {}).get(slot)
    if adapter is not None:
        return adapter, "model-registration"
    adapter = data.get("nvl_fallbacks", {}).get(slot)
    if adapter is not None:
        return adapter, "vendor-fallback"
    return None, "unregistered"
