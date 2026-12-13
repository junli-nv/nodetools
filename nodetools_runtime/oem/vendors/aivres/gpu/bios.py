"""SPEC-referenced Aivres/KAYTUS candidates; hardware acceptance is separate."""

import re
from urllib.parse import quote

from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.errors import TransportError
from nodetools_runtime.subjects import common
from nodetools_runtime.oem.bios_checks import child_path
from nodetools_runtime.oem.bios_checks import processor_vendor

# Formal sources and exclusions are recorded in docs/bios-profiles/aivres/README.md.
OPT_INTEL = {
    "SNC": "Disabled",
    "IntelVirtualizationTechnology": "Disabled",
    "HardwarePrefetcher": "Disabled",
}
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
EXTRA_TOPOLOGY = ("NodeInterleaving", "SocketInterleaving", "VirtualNuma")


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


def choose_fields(current, vendor):
    profile = OPT_INTEL if vendor == "intel" else OPT_AMD
    selected = {}
    for control, target in profile.items():
        aliases = ALIASES.get(control, (control,))
        names = {normalized(name) for name in aliases}
        matches = [path for path in current if normalized(path[-1]) in names]
        if len(matches) != 1:
            raise CapUnsupported("Missing or ambiguous BIOS opt control: " + aliases[0])
        path = matches[0]
        if not isinstance(current[path], str):
            raise CapUnsupported("BIOS opt requires an enumerated string: " + ".".join(path))
        selected[path] = target
    # Published controls that merge sockets or split virtual NUMA must not
    # override the operator's one-domain-per-socket policy.
    for alias in EXTRA_TOPOLOGY:
        matches = [path for path in current if normalized(path[-1]) == normalized(alias)]
        if len(matches) > 1:
            raise CapUnsupported("Ambiguous BIOS topology control: " + alias)
        if matches:
            selected[matches[0]] = "Disabled"
    return selected


def registry(device, active):
    name = active.get("AttributeRegistry")
    if not isinstance(name, str) or not name:
        raise CapUnsupported("Aivres/KAYTUS BIOS opt requires a firmware AttributeRegistry; "
                             "no automatic staging without allowed-value metadata. "
                             "Manual nodebios NODE --set KEY=VALUE remains available.")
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


def targets(device, active, current, selected):
    rows = registry(device, active)
    result = {}
    for path, desired in selected.items():
        full = {".".join(path), "/".join(path)}
        exact = [r for r in rows if isinstance(r, dict) and r.get("AttributeName") in full]
        matches = exact or [r for r in rows if isinstance(r, dict)
                            and r.get("AttributeName") == path[-1]]
        if len(matches) != 1:
            raise CapUnsupported("Missing or ambiguous BIOS registry field: " + ".".join(path))
        row = matches[0]
        if row.get("ReadOnly") is not False or row.get("Type") != "Enumeration":
            raise CapUnsupported("BIOS opt requires a writable enumeration: " + ".".join(path))
        values = [v for v in row.get("Value") or [] if isinstance(v, dict)]
        ids = [v.get("ValueName") for v in values]
        if any(not isinstance(v, str) for v in ids) or len(set(ids)) != len(ids):
            raise CapUnsupported("BIOS opt requires unique enumeration IDs: " + ".".join(path))
        labels = [v.get("ValueDisplayName") for v in values]
        aliases = {"disabled", "disable", "off"} if desired == "Disabled" else {"nps1", "1"}
        candidates = [v for v in values if normalized(
            v.get("ValueDisplayName") or v.get("ValueName")) in aliases]
        if len(candidates) != 1:
            raise CapUnsupported("BIOS opt target is unsupported or ambiguous: " + ".".join(path))
        value = candidates[0]
        if current[path] in ids:
            encoded = value.get("ValueName")
        elif current[path] in labels:
            encoded = value.get("ValueDisplayName")
        else:
            raise CapUnsupported("BIOS registry does not describe current value: " + ".".join(path))
        if not isinstance(encoded, str):
            raise CapUnsupported("BIOS opt target has an unsupported type: " + ".".join(path))
        result[path] = encoded
    return result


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
    selected = choose_fields(current, vendor)
    expected = targets(device, active, current, selected)
    pending = leaves(common.resource(device, target, required=True).get("Attributes"))
    rows = ["{}: {}: active={}, pending={}, target={}".format(
        device.name, ".".join(p), current[p], pending.get(p, "<none>"), value)
        for p, value in expected.items()]
    if dry_run:
        return rows + [device.name + ": BIOS opt preview only; no settings written."]
    if all(current[p] == value and pending.get(p, value) == value
           for p, value in expected.items()):
        return [device.name + ": BIOS opt already active."]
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
    return rows + [device.name + ": BIOS opt pending settings verified; reboot separately, "
                   "then verify active values and one NUMA domain per CPU socket."]


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.hgx.aivres_bios', (), alias=True)
