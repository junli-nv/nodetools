"""Dell HGX BlueField NIC configuration from nodebf3.dell."""
import re
from nodetools_runtime.errors import CapUnsupported, TransportError

_GROUP = "NIC.BlueFieldInternalCpuConfiguration"
_PAIRS = re.compile(r"^(NIC\.BlueFieldInternalCpuConfiguration\.\d+)\s+"
                    r"\[Key=([\w.-]+)#BlueFieldInternalCpuConfiguration\]", re.M)


def configure(adapter, device, preview=False):
    if (device.role != "compute" or device.vars.get("platform") != "hgx"
            or device.vars.get("oem") != "dell"):
        raise CapUnsupported("BlueField NIC mode requires a Dell HGX compute node")
    if device.vars.get("system_id", "System.Embedded.1") != "System.Embedded.1":
        raise CapUnsupported("BlueField NIC mode requires the host system")
    run = lambda *args: adapter._racadm(device, *args)
    pairs = _PAIRS.findall(run("get", _GROUP))
    if (not pairs or len({p[0] for p in pairs}) != len(pairs)
            or len({p[1] for p in pairs}) != len(pairs)):
        raise CapUnsupported("expected unique BlueField groups and NIC targets")
    selected = []
    for group, slot in pairs:
        text = run("get", group + ".InternalCpuOffloadEngine")
        value = re.search(r"^InternalCpuOffloadEngine=(Enabled|Disabled)\s*$", text, re.M)
        if not value:
            raise TransportError("missing BlueField offload state for " + slot)
        selected.append((group, slot, value[1]))
    lines = []
    for group, slot, current in selected:
        lines.append(f"{slot} InternalCpuOffloadEngine={current} -> Disabled")
        if current == "Disabled":
            continue
        if preview:
            lines += [f"racadm set {group}.InternalCpuOffloadEngine Disabled",
                      f"racadm jobqueue create {slot} -r none -s TIME_NOW -e TIME_NA"]
            continue
        run("set", group + ".InternalCpuOffloadEngine", "Disabled")
        text = run("get", group + ".InternalCpuOffloadEngine")
        if not re.search(r"^InternalCpuOffloadEngine=Disabled\s*$", text, re.M):
            raise TransportError("BlueField staged value not confirmed for " + slot)
        response = run("jobqueue", "create", slot, "-r", "none", "-s", "TIME_NOW", "-e", "TIME_NA")
        ids = set(re.findall(r"\bJID_[A-Za-z0-9_]+\b", response))
        if len(ids) != 1:
            raise TransportError("BlueField staged but task creation unconfirmed for " + slot)
        lines.append("task " + ids.pop())
    if not preview:
        lines.append("BlueField NIC configuration staged. Reboot separately to activate.")
    return [adapter._label(device, line) for line in lines]
