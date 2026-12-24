"""XE9780 deferred boot settings and BIOS configuration jobs. No power actions."""
import re
import shlex
import time

from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.subjects import netboot
from .bios import BIOS, SYSTEM, OPT_INTEL, matches_preset, order_error, pending_error
from .power_policy import MANAGER

SETTINGS = SYSTEM + "/Settings"
JOBS = "/redfish/v1/JobService/Jobs"
CONFIG = "ConfigBIOS:BIOS.Setup.1-1"
ENDED = {"Completed", "Exception", "Cancelled", "Canceled"}


def read(device, path):
    row = device.redfish.get(path) or {}
    if row.get("@odata.id") != path.split("?")[0]:
        raise TransportError("missing or unexpected resource " + path)
    return row


def check_host(device):
    for field, path in (("system_id", SYSTEM), ("manager_id", MANAGER), ("chassis_id", SYSTEM)):
        if device.vars.get(field) not in (None, "", path.rsplit("/", 1)[1]):
            raise CapUnsupported("requires XE9780 host and iDRAC")
    h = read(device, SYSTEM)
    if h.get("Model") != "PowerEdge XE9780" or h.get("Manufacturer") != "Dell Inc.":
        raise CapUnsupported("requires Dell PowerEdge XE9780")
    return h


def queue(device):
    data = read(device, JOBS + "?$expand=*($levels=1)")
    rows = data.get("Members")
    if (not isinstance(rows, list) or len(rows) != data.get("Members@odata.count")
            or data.get("Members@odata.nextLink") or data.get("@odata.nextLink")
            or any(not row.get("Id") or not row.get("JobState") or not row.get("Name") for row in rows)
            or len({row["Id"] for row in rows}) != len(rows)):
        raise TransportError("incomplete iDRAC job queue")
    return rows


def dell_job(row):
    return (row.get("Oem") or {}).get("Dell") or {}


def lc_busy(row):
    return any("JCP024" in str(source.get(key))
               for source in (row, dell_job(row)) for key in ("MessageId", "Message"))


def ended(row):
    oem = dell_job(row).get("OemJobState")
    return (row.get("JobState") in ENDED and not lc_busy(row)
            and (not oem or oem in ENDED or oem in ("RebootCompleted", "CompletedWithErrors", "Failed")))


def job_state(row):
    state = row.get("JobState", "Unknown")
    oem = dell_job(row).get("OemJobState")
    if lc_busy(row):
        return f"Lifecycle Controller busy (JCP024, JobState={state})"
    if not oem or oem == state:
        return state
    if scheduled_ok(row, row.get("Id")):
        return "Scheduled"
    return f"{state} (Dell={oem})"


def idle(device):
    active = [j["Id"] for j in queue(device) if not ended(j)]
    if active:
        raise CapUnsupported("active iDRAC jobs: " + ", ".join(active))


def orders(device, host):
    link = (host.get("@Redfish.Settings") or {}).get("SettingsObject") or {}
    settings = read(device, SETTINGS)
    current, pending = (x.get("Boot") or {} for x in (host, settings))
    a, b = current.get("BootOrder"), pending.get("BootOrder")
    if (link.get("@odata.id") != SETTINGS or not isinstance(a, list) or not a
            or not isinstance(b, list) or len(a) != len(set(a)) or sorted(a) != sorted(b)
            or any(not re.fullmatch(r"Boot[0-9A-Fa-f]{4}", k) for k in a)
            or any(x.get("BootSourceOverrideEnabled") != "Disabled" for x in (current, pending))
            or (settings.get("@Redfish.SettingsApplyTime") or {}).get("ApplyTime") != "Deferred"):
        raise CapUnsupported("verify persistent order, deferred settings and boot overrides")
    return a, b


def staged(device):
    host = check_host(device)
    current, pending = orders(device, host)
    bios = read(device, BIOS)
    settings = read(device, BIOS + "/Settings")
    active = bios.get("Attributes") or {}
    values = settings.get("Attributes")
    if active.get("BootMode") != "Uefi" or not isinstance(values, dict):
        raise CapUnsupported("expected UEFI and readable pending BIOS attributes")
    targets = OPT_INTEL
    if not matches_preset(active, values, targets):
        raise pending_error(device, active, values, targets)
    return current, pending, values


def report(j):
    state = job_state(j)
    return f'{j["Id"]} {state} {j.get("PercentComplete", "-")}% {j.get("JobStatus", "-")}'


def job(device, action, options):
    check_host(device)
    if action == "jobs":
        rows = [report(j) for j in queue(device) if j["Name"] == CONFIG]
        return netboot.label(device, rows or ["No BIOS configuration jobs"])
    if action != "apply":
        raise CapUnsupported("unknown BIOS job action")
    values = read(device, BIOS + "/Settings").get("Attributes")
    snapshot = staged
    if isinstance(values, dict) and any(k.startswith(("PxeDev", "HttpDev")) for k in values):
        from . import pxe_binding
        if set(values).issubset(pxe_binding.SWITCHES):
            snapshot = pxe_binding.enabled_snapshot
        elif any(k.startswith(("PxeDev", "HttpDev")) and k not in pxe_binding.SWITCHES
                 for k in values):
            snapshot = pxe_binding.for_job
        # Mixed preset switches and CPU attributes use the strict preset validator.
    before = snapshot(device)
    if before[2] != values:
        raise TransportError("pending settings changed during validation")
    current, pending, attrs = before
    order = ",".join(pending)
    lines = ["Current: " + ",".join(current), "Settings: " + order]
    lines.extend(f"{k}={v}" for k, v in sorted(attrs.items()))
    from .pxe_binding import scheduled
    changed = bool(attrs) or pending != current
    if options.bios_dry_run:
        if pending != current:
            lines.append("Review pending order before apply --boot-order " + order)
        jid = scheduled(device, changed)
        if jid:
            lines.append(f"{jid} already Scheduled")
        return netboot.label(device, lines + ["Preview only; no job created"])
    if options.boot_order != (order if pending != current else None):
        raise CapUnsupported(f"boot order differs; review ./nodebios {device.name} apply --dry-run")
    if not changed:
        idle(device)
        return netboot.label(device, ["No pending changes; no job created"])
    if snapshot(device) != before:
        raise TransportError("pending settings changed concurrently")
    jid = scheduled(device, True)
    if jid:
        return netboot.label(device, lines + [f"{jid} already Scheduled; no new job created"])
    return netboot.label(device, lines + [create_job(device), "No reboot requested; verify after reboot"])


def scheduled_ok(row, jid):
    dell = dell_job(row)
    return (not lc_busy(row) and row.get("Id") == jid and row.get("Name") == CONFIG
            and row.get("JobState") in ("Starting", "Scheduled", "New", "Pending")
            and (dell.get("OemJobState") or row.get("JobState")) == "Scheduled"
            and row.get("JobStatus") == "OK" and not dell.get("ActualRunningStartTime"))


def create_job(device):
    """Submit once after caller checks the pending settings and queue. Never reboot."""
    from .racadm import Racadm
    deadline = getattr(device.redfish, "_deadline", None)
    if not isinstance(deadline, (float, int)):
        deadline = time.monotonic() + 126
    budget = min(36, deadline - time.monotonic())
    if budget <= 0:
        raise TransportError("deadline exceeded before BIOS job submission")
    client = Racadm(device.address, device.cred("bmc_username"), device.cred("bmc_password"), timeout=budget)
    try:
        out = client.run("jobqueue", "create", "BIOS.Setup.1-1", "-s", "TIME_NOW")
    except TransportError as exc:
        raise TransportError(f"{exc}. Check ./nodebios {device.name} jobs before retrying") from None
    ids = set(re.findall(r"\bJID_\d+\b", out))
    if len(ids) != 1:
        raise TransportError(f"job ID uncertain; inspect ./nodebios {device.name} jobs before retrying")
    jid = ids.pop()
    end = min(deadline, time.monotonic() + 90)
    hint = f"check ./nodetask {device.name} {jid} before retrying"
    reason = "job details unavailable"
    for delay in (0, 1, 2, 4) + (5,) * 16 + (2,):
        if time.monotonic() + delay >= end:
            break
        if delay:
            time.sleep(delay)
        try:
            row = device.redfish.get(JOBS + "/" + jid) or {}
        except TransportError as exc:
            raise TransportError(f"{jid} scheduling unconfirmed ({type(exc).__name__}); {hint}") from exc
        if not row:
            continue
        if (row.get("Id") != jid or row.get("Name") != CONFIG
                or row.get("@odata.id") != JOBS + "/" + jid):
            reason = "unexpected job identity"
            break
        if scheduled_ok(row, jid):
            return report(row)
        dell = dell_job(row)
        state = dell.get("OemJobState") or row.get("JobState")
        reason = f"state={job_state(row)}, status={row.get('JobStatus', 'unknown')}"
        if not row.get("JobState"):
            reason = "missing JobState"
        stop = ENDED | {"Failed", "Running", "CompletedWithErrors", "RebootCompleted"}
        if (row.get("JobState") in stop or state in stop
                or row.get("JobStatus") in ("Critical", "Warning")):
            break
    raise TransportError(f"{jid} scheduling unconfirmed ({reason}); {hint}")


def bind_plan(device, plan):
    if getattr(device.options, "netboot_count", 0) > 1:
        if not getattr(device, "address", None):
            raise CapUnsupported("expected one node or named batch targets with BMC addresses")
        plan.bmc_address = device.address.casefold()
        plan.node_name = device.name
    return plan


def verify_plan(device, plan):
    opts = device.options
    if getattr(opts, "netboot_dry_run", False):
        raise CapUnsupported("cannot execute a preview")
    plans = getattr(opts, "netboot_plans", None) or {}
    if getattr(opts, "netboot_count", 0) > 1:
        address = device.address.casefold()
        if (len(plans) != opts.netboot_count or plans.get(device.name) is not plan
                or getattr(plan, "node_name", None) != device.name
                or getattr(plan, "bmc_address", None) != address):
            raise CapUnsupported("batch plan identity changed")
        if sum(getattr(item, "bmc_address", None) == address for item in plans.values()) != 1:
            raise CapUnsupported("duplicate BMC address in batch")


class BootPlan(netboot.Plan):
    def read_order(self, device):
        verify_plan(device, self)
        device.redfish.use_identity_encoding()
        idle(device)
        current, pending, attrs = staged(device)
        if attrs or current != self.active:
            raise TransportError("active boot order changed after preflight")
        rf = device.redfish
        if not rf._etags.get(rf.url(SETTINGS)):
            raise TransportError("missing ETag for conditional boot settings update")
        return {"BootOrder": pending}

    def request(self):
        return {"Boot": self.after, "@Redfish.SettingsApplyTime": {"ApplyTime": "Deferred"}}, SETTINGS

    def describe(self, device, order=None, message=None):
        if order is not None:
            message = f"Settings verified; no job created. Review ./nodebios {shlex.quote(device.name)} apply --dry-run"
        return super().describe(device, order, message)


def prefer(device, options, filters, family, names, order, pending, preview):
    rows = [r for r in options if r.matches(filters, family)]
    if not rows or not filters:
        raise CapUnsupported("no matching PXE options")

    def port(row):
        m = re.fullmatch(r"NIC\.Slot\.(\d+)-(\d+)", str(row.fields.get("port")), re.I)
        if not m or not row.mac or str(row.fields.get("slot")) != m[1]:
            raise CapUnsupported("unverified physical PXE port")
        return int(m[1]), int(m[2])

    keys = [r.key for r in sorted(rows, key=port)]
    if (len(set(keys)) != len(rows) or len({port(r) for r in rows}) != len(rows)
            or len({r.mac for r in rows}) != len(rows) or not set(keys).issubset(order)):
        raise CapUnsupported("cannot uniquely map PXE options to BootOrder")
    after = keys + [k for k in order if k not in keys]
    if pending not in (order, after):
        raise order_error(device, order, pending, after)
    if preview:
        lines = ["Preview only", "Current: " + " -> ".join(order), "Proposed: " + " -> ".join(after),
                 "Settings: " + " -> ".join(pending)]
        return lines + [f"{k} {names[netboot.reference(k)]}" for k in after]
    if not getattr(device.options, "netboot_count", None) or family != "ipv4":
        raise CapUnsupported("XE9780 writes require explicit targets and IPv4")
    if device.options.netboot_count > 1 and not getattr(device, "address", None):
        raise CapUnsupported("expected one node or named batch targets with BMC addresses")
    idle(device)
    if staged(device) != (order, pending, {}):
        raise TransportError("boot settings changed during preflight")
    plan = BootPlan(SETTINGS, SYSTEM, {"BootOrder": pending.copy()}, {"BootOrder": after},
                    {netboot.reference(r.key): r for r in options},
                    {netboot.reference(k) for k in keys}, names)
    plan.active = order.copy()
    return bind_plan(device, plan)


def clear_task_queue(adapter, device, dry_run):
    """Force-clear the whole queue once. Never retry an uncertain write."""
    check_host(device)
    rows = queue(device)
    if not rows:
        return ["Empty iDRAC queue. No changes made."]
    if dry_run:
        return [f"Would clear ALL {len(rows)} jobs, including history and running jobs. No changes made."] + [
            f"{row['Id']} {row['Name']} {job_state(row)}" for row in rows]
    output = adapter._racadm(device, "jobqueue", "delete", "-i", "JID_CLEARALL_FORCE")
    if not re.search(r"(?m)^\s*RAC1032:\s*JID_CLEARALL_FORCE\b", output):
        raise TransportError("Queue clear unconfirmed. Check iDRAC before retrying.")
    return [f"Queue clear accepted. Wait 120 seconds, then verify: nodetask {device.name} --clear-all --dry-run"]


def cancel_task(device, task_id, dry_run):
    """Cancel one pending JobService job. Never clear the queue or retry DELETE."""
    if not re.fullmatch(r"JID_[0-9]+", task_id or ""):
        raise CapUnsupported("expected a Dell job ID such as JID_123456")
    check_host(device)
    path = JOBS + "/" + task_id
    row = read(device, path)
    state = row.get("JobState")
    phase = dell_job(row).get("OemJobState")
    if row.get("Id") != task_id or not row.get("Name"):
        raise CapUnsupported("job identity mismatch")
    if (state not in ("New", "Pending", "Scheduled", "Starting")
            or phase not in (None, "New", "Pending", "Scheduled")
            or (state == "Starting" and phase != "Scheduled")
            or row.get("PercentComplete") != 0 or row.get("JobStatus") not in ("OK", None)):
        raise CapUnsupported(f"{task_id} {job_state(row)} is not a pending job at 0%; no DELETE sent")
    label = f"{task_id} {row['Name']}"
    if dry_run:
        return [f"{label} {job_state(row)}: would cancel; no DELETE sent"]
    status, body = device.redfish.delete(path)
    if status not in (200, 202, 204):
        info = body.get("error") if isinstance(body, dict) else None
        messages = info.get("@Message.ExtendedInfo") if isinstance(info, dict) else None
        if isinstance(messages, list) and any(isinstance(m, dict) and
                str(m.get("MessageId")).endswith(".JCP015") for m in messages):
            raise CapUnsupported(f"{task_id} JCP015: iDRAC cannot delete a running job")
        raise TransportError(f"{task_id} cancellation failed (HTTP {status})")
    try:
        remaining = [j for j in queue(device) if j["Id"] == task_id]
    except (TransportError, CapUnsupported):
        raise TransportError(f"{task_id} cancellation accepted, queue verification failed") from None
    if not remaining or remaining[0]["JobState"] in ("Cancelled", "Canceled"):
        return [f"{label} cancellation verified in job queue"]
    raise TransportError(f"{task_id} cancellation accepted but unconfirmed; check nodetask {device.name} {task_id}")
