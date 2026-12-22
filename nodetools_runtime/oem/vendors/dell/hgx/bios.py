"""XE9780 Intel BIOS presets. Reference settings only, no lifecycle job or power action."""
import re
import shlex

from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.oem.bios_checks import child_path, processor_vendor
from nodetools_runtime.subjects.common import patch_and_confirm
from .power_policy import SYSTEM, resource

BASE_INTEL = {"SubNumaCluster": "Disabled", "ProcVirtualization": "Disabled"}
OPT_INTEL = {**BASE_INTEL, "SysProfile": "PerfOptimized"}
ALIASES = {}
BIOS = SYSTEM + "/Bios"


def pending_error(device, current, pending, targets=None, *, exact=False):
    node = shlex.quote(device.name)
    if not isinstance(pending, dict):
        return TransportError(f"missing pending attributes. Check ./nodebios {node} pending")
    keys = set(pending)
    if exact and targets is not None:
        keys.update(targets)
    details = []
    for key in sorted(keys):
        if targets is not None and key in targets and key in pending and pending[key] == targets[key]:
            continue
        active = current.get(key, "<unknown>")
        staged = pending.get(key, "<none>")
        target = "<unverified>" if targets is None else targets.get(key, "<unchanged>")
        if re.search("password|passwd|secret|token|key|credential|passphrase", key, re.I):
            active = staged = target = "<hidden>"
        details.append(f"{key} current={active} pending={staged} target={target}")
    return CapUnsupported("conflicting pending BIOS settings: " + "; ".join(details)
                          + f". Check ./nodebios {node} pending")


def order_error(device, current, pending, target):
    node = shlex.quote(device.name)
    return CapUnsupported(f"conflicting pending BootOrder current={','.join(current)} "
                          f"pending={','.join(pending)} target={','.join(target)}. "
                          f"Check ./nodebootorder {node} and ./nodebios {node} jobs")


def apply(device, dry_run=False, base=False):
    if device.vars.get("system_id") not in (None, "", "System.Embedded.1"):
        raise CapUnsupported("XE9780 BIOS requires the host system")
    system = resource(device, SYSTEM)
    if (system.get("Manufacturer") != "Dell Inc." or system.get("Model") != "PowerEdge XE9780"
            or processor_vendor(device, SYSTEM, system) != "intel"):
        raise CapUnsupported("BIOS preset requires Dell PowerEdge XE9780 with Intel CPUs")
    active = resource(device, BIOS)
    settings = (active.get("@Redfish.Settings") or {}).get("SettingsObject") or {}
    path = child_path(settings.get("@odata.id"), BIOS)
    if path != BIOS + "/Settings":
        raise CapUnsupported("unexpected BIOS settings path")
    registry = device.redfish.get(BIOS + "/BiosRegistry") or {}
    pending = resource(device, path)
    if (not registry.get("Id") or active.get("AttributeRegistry") != registry["Id"]
            or pending.get("AttributeRegistry") != registry["Id"]):
        raise CapUnsupported("BIOS registry mismatch")
    current, staged = active.get("Attributes"), pending.get("Attributes")
    if not isinstance(current, dict) or not isinstance(staged, dict):
        raise TransportError("missing BIOS settings")
    preset = BASE_INTEL if base else OPT_INTEL
    if any(k not in preset or preset[k] != v for k, v in staged.items()):
        raise pending_error(device, current, staged, preset)
    staged = staged.copy()
    for key in ("NodeInterleave", "VirtualNuma"):
        if staged.get(key, current.get(key)) != "Disabled":
            raise CapUnsupported("verify NUMA topology before staging: " + key)
    entries = (registry.get("RegistryEntries") or {}).get("Attributes", [])
    changes, targets, lines = {}, {}, []
    for key, target in preset.items():
        rows = [row for row in entries if row.get("AttributeName") == key]
        field = rows[0] if len(rows) == 1 else {}
        allowed = [v.get("ValueName") for v in field.get("Value", [])]
        reason = ""
        if (field.get("Type") != "Enumeration" or field.get("Hidden") is not False
                or target not in allowed or current.get(key) not in allowed):
            reason = "missing or unverified enumeration"
        elif staged.get(key, current[key]) != target:
            if field.get("ReadOnly") is not False or field.get("Immutable", False) is not False:
                reason = "read-only or unknown writability"
            else:
                changes[key] = target
        if reason and (key in BASE_INTEL or key in staged):
            raise CapUnsupported(key + ": " + reason)
        if not reason:
            targets[key] = target
        lines.append(f"{key} current={current.get(key)} pending={staged.get(key)} target={target} "
                     + ("skipped " + reason if reason else "change" if key in changes else "matched"))
    if not base:
        lines.append("ProcCStates and ProcTurboMode retained under profile control")
    if dry_run:
        lines.append("preview only")
    elif changes:
        if resource(device, path).get("Attributes") != staged:
            raise TransportError("pending BIOS settings changed concurrently")
        def confirmed():
            values = resource(device, path).get("Attributes")
            if not isinstance(values, dict):
                raise TransportError("invalid pending BIOS readback")
            if any(k not in targets or v != targets[k] for k, v in values.items()):
                raise TransportError("pending BIOS settings changed concurrently")
            active_values = resource(device, BIOS).get("Attributes") or {}
            return all(values.get(k, active_values.get(k)) == v for k, v in targets.items())

        patch_and_confirm(device, path, changes, confirmed, inspect_command=f"./nodebios {shlex.quote(device.name)} pending")
        lines.append("staged and read back, activation not verified")
    else:
        lines.append("no changes required")
    return [f"{device.name}: {line}" for line in lines]
