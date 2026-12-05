"""Candidate HGX BIOS optimization; staging is not performance certification."""

from urllib.parse import quote

from ...errors import CapUnsupported
from ...subjects import bios, common

SYSTEM = "/redfish/v1/Systems/1"
TARGET = SYSTEM + "/Bios/SD"
MODELS = {"SYS-822GS-NBRT", "SYS-822GS-NB3RT"}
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


def apply_opt(device, dry_run=False):
    if common.system_path(device, device.vars.get("system_id") or "1") != SYSTEM:
        raise CapUnsupported("SMC BIOS opt requires Systems/1")
    system = common.resource(device, SYSTEM, required=True)
    vendor = str(system.get("Manufacturer") or "").lower().replace(" ", "")
    if (str(system.get("Model") or "").upper() not in MODELS
            or "supermicro" not in vendor):
        raise CapUnsupported("BIOS opt is implemented only for SMC SYS-822GS-NBRT/NB3RT")
    active = common.resource(device, SYSTEM + "/Bios", required=True)
    current = active.get("Attributes") or {}
    missing = [k for k in OPT if not isinstance(current.get(k), str)]
    if missing:
        raise CapUnsupported("Missing BIOS opt fields: " + ", ".join(missing))
    _registry(device, active)
    pending = common.resource(device, TARGET, required=True).get("Attributes") or {}
    rows = ["{}: {}: active={}, pending={}, target={}".format(
        device.name, k, current[k], pending.get(k, "<none>"), v) for k, v in OPT.items()]
    if dry_run:
        return rows + [device.name + ": BIOS opt preview only; no settings written."]
    if all(current[k] == v and pending.get(k, v) == v for k, v in OPT.items()):
        return [device.name + ": BIOS opt already active."]
    if any(pending.get(k) != v for k, v in OPT.items()):
        bios.stage_flat_base(device, TARGET, dict(OPT))
    return rows + [
        device.name + ": BIOS opt pending settings verified; active BIOS may differ.",
        device.name + ": Allow 4 minutes, then power-cycle separately and verify active BIOS.",
    ]
