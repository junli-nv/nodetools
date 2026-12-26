"""XE9780 Intel BIOS presets. Reference settings only, no lifecycle job or power action."""
import re
import shlex

from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.oem.bios_checks import child_path, processor_vendor
from nodetools_runtime.subjects.common import patch_and_confirm
from .power_policy import SYSTEM, resource

SWITCHES = tuple(f"{kind}Dev{i}EnDis" for kind in ("Pxe", "Http") for i in range(1, 5))
COUNT = "NumberOfPxeDevices"

BASE_INTEL = {
    # Allow unattended POST. Hardware errors still require iDRAC review.
    "ErrPrompt": "Disabled",
    # Enable logical slots only. Preserve interface bindings and boot order.
    COUNT: 4,
    **dict.fromkeys(SWITCHES, "Enabled"),
    # Keep CPU topology predictable for the scheduler and process affinity.
    "LogicalProc": "Enabled",
    "CpuPaLimit": "Disabled",  # Remove the legacy physical address width cap.
    "MadtCoreEnumeration": "Linear",  # Recheck CPU IDs after activation.
    "SubNumaCluster": "Disabled",
    "VirtualNuma": "Disabled",
    "ProcVirtualization": "Disabled",  # Bare-metal compute nodes only.
    "ProcCores": "All",

    # Memory layout and maintenance
    "NodeInterleave": "Disabled",
    "MemOpMode": "OptimizerMode",  # May replace mirroring or sparing.
    "MemPatrolScrub": "Standard",
    "MemRefreshRate": "1x",
}

OPT_INTEL = {
    **BASE_INTEL,
    # Keep Custom ahead of dependent fields. The staging loop checks the
    # planned profile transition before accepting a firmware-locked setting.
    "WorkloadProfile": "NotConfigured",
    "SysProfile": "Custom",
    "WorkloadConfiguration": "Balance",

    # CPU power management
    "ProcPwrPerf": "OsDbpm",  # OS policy control, no Linux driver guarantee.
    "ProcTurboMode": "Enabled",
    # Leave idle states available for per-workload OS tuning.
    "ProcC1E": "Enabled",
    "ProcCStates": "Enabled",
    "MonitorMwait": "Enabled",
    "EnergyEfficientTurbo": "Disabled",

    # Memory and cache. LLC prefetch is a fleet choice, not a benchmark result.
    "MemFrequency": "MaxPerf",
    "LlcPrefetch": "Disabled",

    # Interconnect and PCIe
    "CpuInterconnectBusLinkPower": "Disabled",
    "PcieAspmL1": "Disabled",

    # Latency optimization
    "LatencyOptimizedMode": "Enabled",
    # Latency mode may hide this field. An absent value needs rechecking.
    "EnergyPerformanceBias": "MaxPower",
}

# Unverified optional fields may be skipped only if not already staged.
OPTIONAL_ATTRIBUTES = frozenset({
    "MemPatrolScrub", "MemRefreshRate",
    "EnergyEfficientTurbo", "CpuInterconnectBusLinkPower", "PcieAspmL1",
    "LlcPrefetch", "WorkloadConfiguration",
    "LatencyOptimizedMode", "EnergyPerformanceBias",
})

# Compare these without authorizing security changes or forcing manual frequencies.
AUDIT_ONLY = {
    "IntelTxt": "Off", "ControlledTurbo": "Disabled",
    "UncoreFrequencyCompute": "ManualUFS", "UncoreFrequencyIO": "ManualUFS",
    "CustomUncoreFrequencyCompute": "1.6GHz", "CustomUncoreFrequencyIO": "1.6GHz",
}

ALIASES = {}
BIOS = SYSTEM + "/Bios"


def matches_preset(current, pending, targets):
    if COUNT in targets and isinstance(current.get(COUNT), str):
        targets = {**targets, COUNT: str(targets[COUNT])}
    effective = {**current, **pending}
    os_mode = (effective.get("SysProfile") == "Custom"
               and effective.get("ProcPwrPerf") == "OsDbpm")
    if ("SysProfile" in pending or "ProcPwrPerf" in pending) and not os_mode:
        return False
    if (os_mode and targets.get("ProcPwrPerf") == "OsDbpm"
            and ("ProcPwrPerf" in pending or "SysProfile" in pending)):
        targets = {**targets, "ControlledTurbo": "Disabled"}
    # iDRAC echoes unchanged Global Memory Integrity on a PA limit transition.
    if (current.get("CpuPaLimit") == "Enabled"
            and pending.get("CpuPaLimit") == targets.get("CpuPaLimit") == "Disabled"
            and current.get("GlbMemIntegrity") == pending.get("GlbMemIntegrity") == "Disabled"):
        targets = {**targets, "GlbMemIntegrity": "Disabled"}
    # XE9780 echoes the existing TXT Off value when virtualization is disabled.
    if (current.get("IntelTxt") == pending.get("IntelTxt") == "Off"
            and current.get("ProcVirtualization") == "Enabled"
            and pending.get("ProcVirtualization") == targets.get("ProcVirtualization") == "Disabled"):
        targets = {**targets, "IntelTxt": "Off"}
    if not all(k in targets and targets[k] == v for k, v in pending.items()):
        return False
    return ("EnergyPerformanceBias" not in pending or os_mode or
            (pending.get("LatencyOptimizedMode") == "Enabled"
             and current.get("EnergyPerformanceBias") == "MaxPower"))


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
    if not details and ("SysProfile" in pending or "ProcPwrPerf" in pending):
        details.append("expected SysProfile=Custom and ProcPwrPerf=OsDbpm together")
    if not details and "EnergyPerformanceBias" in pending:
        details.append("EnergyPerformanceBias without a verified profile or latency change")
    return CapUnsupported("conflicting pending BIOS settings: " + "; ".join(details)
                          + f". Check ./nodebios {node} pending")


def order_error(device, current, pending, target):
    node = shlex.quote(device.name)
    return CapUnsupported(f"conflicting pending BootOrder current={','.join(current)} "
                          f"pending={','.join(pending)} target={','.join(target)}. "
                          f"Check ./nodebootorder {node} and ./nodebios {node} jobs")


def custom_unlocks(registry, key):
    # Only accept a single, explicit profile lock on this attribute.
    locks = [d.get("Dependency", {}) for d in registry["RegistryEntries"].get("Dependencies", [])
             if d.get("Dependency", {}).get("MapToAttribute") == key
             and d["Dependency"].get("MapToProperty") == "ReadOnly"]
    return (len(locks) == 1 and locks[0].get("MapToValue") is True
            and locks[0].get("MapFrom") == [{
                "MapFromAttribute": "SysProfile", "MapFromProperty": "CurrentValue",
                "MapFromCondition": "NEQ", "MapFromValue": "Custom"}])


def _read_state(device):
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
    entries = (registry.get("RegistryEntries") or {}).get("Attributes", [])
    return path, registry, current, staged, entries


def check(device):
    """Report the OPT targets even when pending settings would block staging."""
    _, _, current, staged, entries = _read_state(device)
    fields = {row["AttributeName"]: row for row in entries if row.get("AttributeName")}
    lines = [f"{'Attribute':<32} {'Current':<16} {'Pending':<16} {'Target':<16} Status"]
    for key, target in {**OPT_INTEL, **AUDIT_ONLY}.items():
        field = fields.get(key, {})
        if key in staged:
            state = "PENDING" if str(staged[key]) == str(target) else "CONFLICT"
        elif field.get("Hidden") is True:
            state = "HIDDEN"
        elif key not in current or not field:
            state = "UNKNOWN"
        elif str(current[key]) == str(target):
            state = "MATCH"
        else:
            state = "DIFF"
        if field.get("ReadOnly") is True:
            state += " READONLY"
        if key in AUDIT_ONLY:
            state += " AUDIT_ONLY"
        lines.append(f"{key:<32} {str(current.get(key, '-')):<16} {str(staged.get(key, '-')):<16} "
                     f"{str(target):<16} {state}")
    if not matches_preset(current, staged, OPT_INTEL):
        lines.append(f"CONFLICT {pending_error(device, current, staged, OPT_INTEL)}")
    return lines


def apply(device, dry_run=False, base=False):
    path, registry, current, staged, entries = _read_state(device)
    preset = BASE_INTEL if base else OPT_INTEL
    if current.get("BootMode") != "Uefi":
        raise CapUnsupported("PXE/HTTP presets require UEFI boot mode")
    if isinstance(current.get(COUNT), str):
        preset = {**preset, COUNT: "4"}
    if not matches_preset(current, staged, preset):
        raise pending_error(device, current, staged, preset)
    staged = staged.copy()
    changes, targets, lines = {}, {}, []
    for key, target in preset.items():
        rows = [row for row in entries if row.get("AttributeName") == key]
        field = rows[0] if len(rows) == 1 else {}
        allowed = [v.get("ValueName") for v in (field.get("Value") or [])]
        # Latency and bias have their own profile-dependent validation below.
        if key in OPTIONAL_ATTRIBUTES and key not in ("LatencyOptimizedMode", "EnergyPerformanceBias"):
            if current.get(key) == target and key not in staged and field.get("Hidden") is False:
                targets[key] = target
                lines.append(f"{key} current={target} pending=None target={target} matched")
                continue
        if key == "MemOpMode":
            # Some registries omit the enum list when only one mode is available.
            if current.get(key) == target and key not in staged:
                targets[key] = target
                lines.append(f"{key} current={target} pending=None target={target} matched")
                continue
            if current.get(key) != target:
                lines.append("WARNING: switching MemOpMode to OptimizerMode may remove memory "
                             "redundancy. Check mirroring or sparing requirements before applying.")
        if key == "EnergyPerformanceBias":
            if staged.get(key, current.get(key)) == target:
                targets[key] = target
                state = "pending" if key in staged else "matched"
                lines.append(f"{key} current={current.get(key)} pending={staged.get(key)} target={target} {state}")
                continue
            if current.get("SysProfile") != "Custom" or field.get("Hidden") is not False:
                lines.append(f"{key} current={current.get(key)} target={target} "
                             "profile-controlled or hidden; verify after activation")
                continue
        reason = ""
        if key == COUNT and field.get("Type") == "Integer":
            low, high = field.get("LowerBound"), field.get("UpperBound")
            step = field.get("ScalarIncrement", 1)
            if (field.get("Hidden") is not False or type(current.get(key)) is not int
                    or any(type(x) is not int for x in (low, high, step))
                    or not low <= 4 <= high or step <= 0 or (4 - low) % step):
                reason = "unverified PXE device count"
        elif (field.get("Type") != "Enumeration" or field.get("Hidden") is not False
                or target not in allowed or current.get(key) not in allowed):
            reason = "missing or unverified enumeration"
        if not reason and staged.get(key, current[key]) != target:
            # Dell accepts the OS power mode together with the Custom profile.
            coupled = (field.get("ReadOnly") is True
                       and (key == "ProcPwrPerf" or
                            (key in ("ProcC1E", "ProcCStates", "MonitorMwait", "MemFrequency", "ProcTurboMode")
                             and custom_unlocks(registry, key)))
                       and changes.get("SysProfile") == "Custom"
                       and current.get("SysProfile") == "PerfOptimized")
            if (field.get("ReadOnly") is not False and not coupled) or field.get("Immutable", False) is not False:
                reason = "read-only or unknown writability"
            else:
                changes[key] = target
        if reason and key not in staged and key in OPTIONAL_ATTRIBUTES:
            lines.append(f"{key} current={current.get(key)} target={target} skipped: {reason}")
            continue
        if reason:
            raise CapUnsupported(f"{key}: {reason}, current={current.get(key)} target={target}")
        targets[key] = target
        status = "change" if key in changes else "pending" if key in staged else "matched"
        lines.append(f"{key} current={current.get(key)} pending={staged.get(key)} target={target} {status}")
    if not base:
        lines.append("Verify CPU frequency driver after activation")
    if dry_run:
        lines.append("preview only")
    elif changes:
        if resource(device, path).get("Attributes") != staged:
            raise TransportError("pending BIOS settings changed concurrently")
        def confirmed():
            values = resource(device, path).get("Attributes")
            if not isinstance(values, dict):
                raise TransportError("invalid pending BIOS readback")
            active_values = resource(device, BIOS).get("Attributes") or {}
            accepted = targets.copy()
            if not base and changes.get("SysProfile") == "Custom":
                accepted["EnergyPerformanceBias"] = "MaxPower"
            if not matches_preset(active_values, values, accepted):
                raise TransportError("pending BIOS settings changed concurrently")
            return all(values.get(k, active_values.get(k)) == v
                       or (k == "EnergyPerformanceBias" and k not in values and k not in active_values
                           and values.get("LatencyOptimizedMode") == "Enabled")
                       for k, v in targets.items())

        patch_and_confirm(device, path, changes, confirmed, inspect_command=f"./nodebios {shlex.quote(device.name)} pending")
        lines.append("staged and read back, activation not verified")
    elif staged:
        lines.append(f"Already staged. Check ./nodebios {shlex.quote(device.name)} pending")
    else:
        if len(targets) == len(preset):
            lines.append("no changes required")
        else:
            lines.append("No writable changes; review skipped, unverified or profile-controlled settings")
    return [f"{device.name}: {line}" for line in lines]
