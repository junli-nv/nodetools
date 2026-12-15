"""Read-only alternatives to the Dell site scripts."""
import re
import time

from nodetools_runtime.errors import CapUnsupported, TransportError


def bluefield_line(slot, value):
    mode = "NIC" if value == "Disabled" else "DPU"
    return f"{slot} configured={mode} InternalCpuOffloadEngine={value}"


def read(device, action):
    if action == "average":
        root = "/redfish/v1/TelemetryService/MetricReports"
        reports = device.redfish.get(root) or {}
        lines = []
        for item in reports.get("Members", []):
            path = item.get("@odata.id", "")
            if not re.fullmatch(re.escape(root) + r"/[A-Za-z0-9_.-]*OME-PMP[A-Za-z0-9_.-]*", path):
                continue
            report = device.redfish.get(path) or {}
            for row in report.get("MetricValues", []):
                label = row.get("Oem", {}).get("Dell", {}).get("Label", "")
                if "Average (5m0s)" in label and row.get("MetricValue") is not None:
                    lines.append(f"{label}={row['MetricValue']}")
        if not lines:
            raise CapUnsupported("no OME-PMP five-minute averages advertised")
        return lines
    opts = device.options
    budget = getattr(opts, "node_timeout", None) or 180
    if getattr(opts, "node_timeout_default", False):
        budget = max(180, budget)
    end = (getattr(device, "deadline_start", None) or time.monotonic()) + budget
    from .racadm import Racadm
    client = Racadm(device.address, device.cred("bmc_username"), device.cred("bmc_password"))

    def run(*args):
        client.timeout = end - time.monotonic()
        if getattr(opts, "timeout_explicit", False):
            client.timeout = min(client.timeout, opts.timeout)
        if client.timeout <= 0:
            raise TransportError("racadm diagnostic budget exhausted")
        return client.run(*args)

    if action == "bf3":
        groups = run("get", "NIC.BlueFieldInternalCpuConfiguration")
        pairs = re.findall(r"^(NIC\.BlueFieldInternalCpuConfiguration\.\d+)\s+"
                           r"\[Key=([\w.-]+)#BlueFieldInternalCpuConfiguration\]", groups, re.M)
        if not pairs:
            raise CapUnsupported("no BlueField CPU configuration reported")
        lines = []
        for group, slot in pairs:
            text = run("get", group + ".InternalCpuOffloadEngine")
            value = re.search(r"^InternalCpuOffloadEngine=(Enabled|Disabled)\s*$", text, re.M)
            if not value:
                raise TransportError("missing offload state for " + slot)
            lines.append(bluefield_line(slot, value[1]))
        return lines
    args = {"trace": ("getsensorinfo",), "history": ("inlettemphistory", "get")}[action]
    lines = [s for s in run(*args).splitlines() if s.strip()]
    if not lines:
        raise TransportError("empty racadm diagnostic response")
    return lines
