"""Capability-checked SMC Intel BIOS profile; staging is not certification."""

import re
from urllib.parse import quote

from ...errors import CapUnsupported
from ...subjects import bios, common

SYSTEM = "/redfish/v1/Systems/1"
TARGET = SYSTEM + "/Bios/SD"
# Only these legacy layouts may omit advertised BIOS/settings links.
LEGACY_MODELS = {"SYS-822GS-NBRT", "SYS-822GS-NB3RT"}
OPT = {
    "WorkloadProfile": "Disabled",
    "SNC": "Disabled",
    "IntelVirtualizationTechnology": "Disabled",
    "PowerPerformanceTuning": "OS Controls EPB",
    "LatencyOptimizedMode": "Enabled",
    "LLCDeadLineAlloc": "Disabled",
    "KTIPrefetch": "Enabled",
    "StaleAtoS": "Disabled",
}


def _registry(device, active):
    name = active.get("AttributeRegistry")
    if not isinstance(name, str) or not name:
        raise CapUnsupported("BIOS opt requires an AttributeRegistry")
    path = "/redfish/v1/Registries/" + quote(name.split(".")[0], safe="")
    data = common.resource(device, path, required=True)
    if "RegistryEntries" not in data:
        locations = data.get("Location") or []
        locations = [r for r in locations if
                     isinstance(r, dict) and r.get("Language", "en").lower().startswith("en")]
        if not locations:
            raise CapUnsupported("BIOS opt requires an English attribute registry location")
        path = locations[0].get("Uri")
        if (not isinstance(path, str) or not path.startswith(("/redfish/v1/", "/registries/"))
                or ".." in path.split("/")):
            raise CapUnsupported("BIOS opt requires a local Redfish registry URI")
        data = common.resource(device, path, required=True)
    rows = (data.get("RegistryEntries") or {}).get("Attributes") or []
    entries = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = row.get("AttributeName")
        if name in OPT:
            if name in entries:
                raise CapUnsupported("Ambiguous BIOS registry field: " + name)
            entries[name] = row
    for name, value in OPT.items():
        row = entries.get(name, {})
        values = [v for v in row.get("Value", []) if isinstance(v, dict)]
        allowed = [v.get("ValueName") for v in values]
        current = (active.get("Attributes") or {}).get(name)
        labels = [v.get("ValueDisplayName") for v in values]
        # SMC exposes display strings in Attributes but numeric registry IDs.
        if current not in allowed and current in labels:
            allowed = labels
        if row.get("ReadOnly") is True or row.get("Type") != "Enumeration" or value not in allowed:
            raise CapUnsupported("BIOS opt does not support {}={}".format(name, value))


def _child_path(path, parent):
    if (not isinstance(path, str) or not path.startswith(parent + "/")
            or not re.fullmatch(r"/[A-Za-z0-9_.~/-]+", path)
            or any(part in ("", ".", "..") for part in path[1:].split("/"))):
        raise CapUnsupported("BIOS opt requires a local child resource of " + parent)
    return path


def _cpu_vendor(data):
    text = " ".join(str(data.get(key) or "") for key in ("Manufacturer", "Model")).lower()
    intel = bool(re.search(r"\bintel\b|genuineintel", text))
    amd = bool(re.search(r"\bamd\b|advanced micro devices|authenticamd", text))
    if intel and amd:
        return "ambiguous"
    architecture = data.get("ProcessorArchitecture", data.get("Architecture"))
    if architecture is not None and architecture not in ("x86", "x86-64", "x86_64"):
        return "other"
    return "amd" if amd else "intel" if intel else None


def _require_intel(device, system_path, system, legacy):
    summary = system.get("ProcessorSummary") or {}
    if not isinstance(summary, dict):
        raise CapUnsupported("Cannot identify CPU vendor for BIOS opt")
    vendor = _cpu_vendor(summary)
    if vendor is None:
        advertised = system.get("Processors")
        if advertised is None and legacy:
            # Existing model evidence establishes Intel CPUs on these layouts.
            return
        if advertised is None:
            raise CapUnsupported("Cannot identify CPU vendor for BIOS opt")
        path = advertised.get("@odata.id") if isinstance(advertised, dict) else None
        path = _child_path(path, system_path)
        collection = common.resource(device, path, required=True)
        members = collection.get("Members")
        if (not isinstance(members, list) or not members
                or collection.get("Members@odata.nextLink")
                or collection.get("Members@odata.count", len(members)) != len(members)):
            raise CapUnsupported("BIOS opt requires complete CPU identification")
        vendors, seen = [], set()
        for member in members:
            oid = member.get("@odata.id") if isinstance(member, dict) else None
            oid = _child_path(oid, path)
            if oid in seen:
                raise CapUnsupported("BIOS opt requires unique processor resources")
            seen.add(oid)
            cpu = common.resource(device, oid, required=True)
            if (cpu.get("Status") or {}).get("State") == "Absent":
                continue
            if cpu.get("ProcessorType", "CPU") != "CPU":
                continue
            vendors.append(_cpu_vendor(cpu))
        vendor = "intel" if vendors and all(v == "intel" for v in vendors) else (
            "amd" if "amd" in vendors else None)
    if vendor == "amd":
        raise CapUnsupported("SMC AMD BIOS opt is not implemented; Intel settings are not applicable. "
                             "Use nodebios NODE --set KEY=VALUE for manual settings.")
    if vendor != "intel":
        raise CapUnsupported("BIOS opt requires a positively identified Intel CPU")


def _resources(device):
    system_path = common.system_path(
        device, device.vars.get("system_id") or device.odm.bios_system)
    system = common.resource(device, system_path, required=True)
    vendor = re.sub(r"[^a-z0-9]", "", str(system.get("Manufacturer") or "").lower())
    if vendor not in {"supermicro", "supermicroinc", "supermicrocomputer",
                      "supermicrocomputerinc"}:
        raise CapUnsupported("BIOS opt requires a Supermicro system")
    summary = system.get("ProcessorSummary") or {}
    if not isinstance(summary, dict):
        raise CapUnsupported("Cannot identify CPU vendor for BIOS opt")
    architecture = summary.get("Architecture")
    if architecture is not None and architecture not in ("x86", "x86-64", "x86_64"):
        raise CapUnsupported("SMC BIOS opt requires the Intel x86 profile")
    legacy = (system_path == SYSTEM
              and str(system.get("Model") or "").upper() in LEGACY_MODELS)
    _require_intel(device, system_path, system, legacy)
    advertised = system.get("Bios")
    if advertised is None and legacy:
        path = SYSTEM + "/Bios"
    else:
        path = advertised.get("@odata.id") if isinstance(advertised, dict) else None
    path = _child_path(path, system_path)
    active = common.resource(device, path, required=True)
    settings = active.get("@Redfish.Settings")
    if settings is None and legacy and path == SYSTEM + "/Bios":
        target = TARGET
    else:
        obj = settings.get("SettingsObject") if isinstance(settings, dict) else None
        target = obj.get("@odata.id") if isinstance(obj, dict) else None
    return active, _child_path(target, path)


def apply_opt(device, dry_run=False):
    active, target = _resources(device)
    current = active.get("Attributes") or {}
    missing = [k for k in OPT if not isinstance(current.get(k), str)]
    if missing:
        raise CapUnsupported("Missing BIOS opt fields: " + ", ".join(missing))
    _registry(device, active)
    pending = common.resource(device, target, required=True).get("Attributes") or {}
    rows = ["{}: {}: active={}, pending={}, target={}".format(
        device.name, k, current[k], pending.get(k, "<none>"), v) for k, v in OPT.items()]
    if dry_run:
        return rows + [device.name + ": BIOS opt preview only; no settings written."]
    if all(current[k] == v and pending.get(k, v) == v for k, v in OPT.items()):
        return [device.name + ": BIOS opt already active."]
    if any(pending.get(k) != v for k, v in OPT.items()):
        bios.stage_flat_base(device, target, dict(OPT))
    return rows + [
        device.name + ": BIOS opt pending settings verified; active BIOS may differ.",
        device.name + ": Allow 4 minutes, then power-cycle separately and verify active BIOS.",
    ]
