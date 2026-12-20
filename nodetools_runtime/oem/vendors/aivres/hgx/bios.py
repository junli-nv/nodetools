"""SPEC-referenced Aivres/KAYTUS candidates; hardware acceptance is separate."""

import re
from urllib.parse import quote

from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.errors import TransportError
from nodetools_runtime.subjects import common
from nodetools_runtime.oem.bios_checks import child_path
from nodetools_runtime.oem.bios_checks import processor_vendor

# Sources and exclusions: docs/hardware/aivres/hgx/kr9288-x3/bios-profiles/README.md.
OPT_INTEL = {
    "SNC": "Disabled",
    "IntelVirtualizationTechnology": "Disabled",
    "Numa": "Enabled",
    "LatencyOptimizedMode": "Enabled",
    "EnergyPerfBias": "Performance",
}
# Restore the GPU baseline only on the matched KR9288 firmware.
KR9288_PREFETCH = {"HardwarePrefetcher": "Enabled", "KTIPrefetch": "Auto"}
OPT_AMD = {
    "NumaNodesPerSocket": "NPS1",
    "SVMMode": "Disabled",
    "L3CacheAsNumaDomain": "Disabled",
}
ALIASES = {
    "SNC": ("SNC", "SubNumaCluster", "SubNumaClustering"),
    "IntelVirtualizationTechnology": ("VMX", "IntelVirtualizationTechnology"),
    "HardwarePrefetcher": ("Hardware Prefetcher", "HardwarePrefetch"),
    "NumaNodesPerSocket": ("NUMA nodes per socket", "NumaNodePerSocket", "NPS"),
    "SVMMode": ("SVM Mode", "SVM"),
    "L3CacheAsNumaDomain": ("L3 Cache as NUMA Domain",
                          "ACPI SRAT L3 Cache as NUMA Domain", "LLC as NUMA Domain"),
}
# Required policy is independent of optional SPEC performance candidates.
OPTIONAL_INTEL = frozenset(OPT_INTEL.keys() | KR9288_PREFETCH.keys()) - {"SNC", "IntelVirtualizationTechnology", "Numa"}
EXTRA_TOPOLOGY = {
    "NodeInterleaving": "Disabled", "SocketInterleaving": "Disabled",
    "VirtualNuma": "Disabled", "Numa": "Enabled",
}
ALIASES.update({
    "LatencyOptimizedMode": ("Latency Optimized Mode", "LatencyOptimizedMode"),
    "KTIPrefetch": ("KTI Prefetch", "KTIPrefetch"),
    "EnergyPerfBias": ("ENERGY_PERF_BIAS_CFG mode", "EnergyPerfBias"),
})
# Native string mappings for the saved KR9288 / BIOS 04.00.07 layout.
# These are OEM adapter data, not a fabricated firmware option description.
# Numeric EPB IDs deliberately have no fallback mapping.
KNOWN_INTEL_VALUES = {
    ("SocketMpLinkConfig", "SNC"): ("Enabled", "Disabled"),
    ("SocketProcessorCoreConfig", "VMX"): ("Enabled", "Disabled"),
    ("SocketProcessorCoreConfig", "Hardware Prefetcher"): ("Enabled", "Disabled"),
    ("SocketPowerManagementConfig", "Latency Optimized Mode"): ("Enabled", "Disabled"),
    ("SocketMpLinkConfig", "KTI Prefetch"): ("Auto", "Enabled", "Disabled"),
    ("SocketCommonRcConfig", "Numa"): ("Enabled", "Disabled"),
    ("SocketCommonRcConfig", "Virtual Numa"): ("Enabled", "Disabled"),
}


def normalized(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def leaves(data, prefix=()):
    if not isinstance(data, dict):
        raise CapUnsupported("BIOS opt requires an Attributes object")
    result = {}
    for key, value in data.items():
        if not isinstance(key, str):
            raise CapUnsupported("BIOS opt requires unambiguous attribute names")
        path = prefix + (key,)
        if isinstance(value, dict):
            result.update(leaves(value, path))
        else:
            result[path] = value
    return result


def choose_fields(current, vendor, known_layout):
    profile = OPT_INTEL if vendor == "intel" else OPT_AMD
    if known_layout:
        profile = {**profile, **KR9288_PREFETCH}
    optional_controls = OPTIONAL_INTEL if vendor == "intel" else ()
    selected, optional, notes = {}, set(), []
    for control, target in profile.items():
        aliases = ALIASES.get(control, (control,))
        names = {normalized(name) for name in aliases}
        matches = [path for path in current if normalized(path[-1]) in names]
        reason = None
        if len(matches) != 1:
            reason = "field missing or ambiguous"
        elif not isinstance(current[matches[0]], str):
            reason = "field is not an enumerated string"
        if reason:
            if control in optional_controls:
                notes.append("skipped optional " + control + ": " + reason)
                continue
            raise CapUnsupported("Required BIOS policy " + control + ": " + reason)
        path = matches[0]
        selected[path] = target
        if control in optional_controls:
            optional.add(path)
    # Exposed topology controls must not defeat one NUMA domain per socket.
    for alias, target in EXTRA_TOPOLOGY.items():
        matches = [path for path in current if normalized(path[-1]) == normalized(alias)]
        if len(matches) > 1:
            raise CapUnsupported("Ambiguous BIOS topology control: " + alias)
        if matches:
            if not isinstance(current[matches[0]], str):
                raise CapUnsupported("Invalid BIOS topology control: " + alias)
            selected[matches[0]] = target
    return selected, optional, notes


def registry(device, active):
    name = active.get("AttributeRegistry")
    if name in (None, ""):
        return None
    if not isinstance(name, str):
        raise CapUnsupported("Invalid firmware BIOS option description identifier")
    path = "/redfish/v1/Registries/" + quote(name.split(".")[0], safe="")
    data = common.resource(device, path, required=True)
    if "RegistryEntries" not in data:
        locations = data.get("Location") or []
        links = [row.get("Uri") for row in locations if isinstance(row, dict)
                 and str(row.get("Language", "en")).lower().startswith("en")]
        if not links:
            raise CapUnsupported("BIOS opt requires an English registry location")
        root = "/redfish/v1" if isinstance(links[0], str) and links[0].startswith("/redfish/v1/") else "/registries"
        path = child_path(links[0], root)
        data = common.resource(device, path, required=True)
    rows = (data.get("RegistryEntries") or {}).get("Attributes")
    if not isinstance(rows, list):
        raise CapUnsupported("BIOS opt requires registry attribute metadata")
    return rows


def registry_target(rows, path, current, desired):
    full = {".".join(path), "/".join(path)}
    exact = [r for r in rows if isinstance(r, dict) and r.get("AttributeName") in full]
    matches = exact or [r for r in rows if isinstance(r, dict)
                        and r.get("AttributeName") == path[-1]]
    if len(matches) != 1:
        raise CapUnsupported("missing or ambiguous BIOS option description")
    row = matches[0]
    if row.get("ReadOnly") is not False or row.get("Type") != "Enumeration":
        raise CapUnsupported("BIOS option is not a writable enumeration")
    values = [v for v in row.get("Value") or [] if isinstance(v, dict)]
    ids = [v.get("ValueName") for v in values]
    if any(not isinstance(v, str) for v in ids) or len(set(ids)) != len(ids):
        raise CapUnsupported("BIOS option has invalid or duplicate enumeration IDs")
    labels = [v.get("ValueDisplayName") for v in values]
    aliases = {
        "Auto": {"auto"},
        "Disabled": {"disabled", "disable", "off"},
        "Enabled": {"enabled", "enable", "on"},
        "NPS1": {"nps1", "1"},
        "Performance": {"performance", "maximumperformance", "maxperformance"},
    }[desired]
    candidates = [v for v in values if normalized(
        v.get("ValueDisplayName") or v.get("ValueName")) in aliases]
    if len(candidates) != 1:
        raise CapUnsupported("BIOS option target is unsupported or ambiguous")
    value = candidates[0]
    if current in ids:
        encoded = value.get("ValueName")
    elif current in labels:
        encoded = value.get("ValueDisplayName")
    else:
        raise CapUnsupported("BIOS option description does not describe its current value")
    if not isinstance(encoded, str):
        raise CapUnsupported("BIOS option target has an unsupported type")
    return encoded


def targets(device, active, current, selected, optional, known_layout):
    rows = registry(device, active)
    result, notes = {}, []
    for path, desired in selected.items():
        try:
            if rows is not None:
                encoded = registry_target(rows, path, current[path], desired)
            else:
                values = KNOWN_INTEL_VALUES.get(path) if known_layout else None
                if not values:
                    raise CapUnsupported("no firmware option description or established OEM value mapping")
                if current[path] not in values or desired not in values:
                    raise CapUnsupported("value is outside the established OEM string mapping")
                encoded = desired
            result[path] = encoded
        except CapUnsupported as error:
            if path not in optional:
                raise CapUnsupported("Required BIOS policy " + ".".join(path) + ": " + str(error)) from error
            notes.append("skipped optional " + ".".join(path) + ": " + str(error))
    if rows is None:
        notes.append("using OEM string mapping for KR9288 / BIOS 04.00.07; "
                     "live staging and activation require separate verification")
    return result, notes


def apply_opt(device, dry_run=False):
    system_path = common.system_path(
        device, device.vars.get("system_id") or device.odm.bios_system)
    system = common.resource(device, system_path, required=True)
    maker = normalized(system.get("Manufacturer") or "")
    if maker not in {"aivres", "aivressystems", "aivressystemsinc", "kaytus",
                     "kaytussystems", "kaytussystemspte", "kaytussystemspteltd"}:
        raise CapUnsupported("BIOS opt requires an Aivres/KAYTUS system")
    vendor = processor_vendor(device, system_path, system)
    if vendor not in ("intel", "amd"):
        raise CapUnsupported("Aivres/KAYTUS BIOS opt requires an identified Intel or AMD CPU")
    link = system.get("Bios")
    parent = child_path(link.get("@odata.id") if isinstance(link, dict) else None, system_path)
    active = common.resource(device, parent, required=True)
    settings = active.get("@Redfish.Settings")
    settings = settings.get("SettingsObject") if isinstance(settings, dict) else None
    target = child_path(settings.get("@odata.id") if isinstance(settings, dict) else None, parent)
    current = leaves(active.get("Attributes"))
    known_layout = (vendor == "intel"
                    and system.get("Model") == "KR9288-X3-A0-F0-01"
                    and system.get("BiosVersion") == "04.00.07")
    selected, optional, notes = choose_fields(current, vendor, known_layout)
    expected, value_notes = targets(device, active, current, selected, optional, known_layout)
    notes.extend(value_notes)
    notes = [device.name + ": " + note for note in notes]
    pending = leaves(common.resource(device, target, required=True).get("Attributes"))
    rows = ["{}: {}: active={}, pending={}, target={}".format(
        device.name, ".".join(p), current[p], pending.get(p, "<none>"), value)
        for p, value in expected.items()]
    if dry_run:
        return rows + notes + [device.name + ": BIOS opt preview only; no settings written."]
    if all(current[p] == value and pending.get(p, value) == value
           for p, value in expected.items()):
        return [device.name + ": BIOS opt already active."] + notes
    if any(pending.get(p) != value for p, value in expected.items()):
        changes = {}
        for path, value in expected.items():
            group = changes
            for key in path[:-1]:
                group = group.setdefault(key, {})
            group[path[-1]] = value
        common.require_write_success(target, common.patch(
            device, target, {"Attributes": changes}, parent))
        readback = leaves(common.resource(device, target, required=True).get("Attributes"))
        mismatch = [".".join(p) for p, value in expected.items() if readback.get(p) != value]
        if mismatch:
            raise TransportError("BIOS opt readback did not match: " + ", ".join(mismatch))
    return rows + notes + [device.name + ": BIOS opt pending settings verified; reboot separately, "
                   "then verify active values and one NUMA domain per CPU socket."]
