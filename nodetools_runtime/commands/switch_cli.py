"""NVSwitch CLI and local result interpretation."""
import concurrent.futures
import copy
import inspect
import json
import re
import sys
import time

from nodetools_runtime.core import switch_probe
from nodetools_runtime.errors import NodetoolsError
from nodetools_runtime.transport import ssh

CHECKS = "version health app link uphy env partition logs rip".split()
LEVELS = ["OK", "UNKNOWN", "WARN", "CRITICAL", "ERROR"]
GOOD = {"UPHY": {"enabled"}, "LinkDown": {"active/linkup"}, "EnvNG": {"ok", "green"},
        "AppRunning": {"ok", "running"}, "Partition": {"healthy", "ok"}}


def summarize(data):
    fields, details, levels = {}, [], ["OK"]
    for key, value in data.items():
        if key == "Inventory":
            fields[key] = value
            levels.append("UNKNOWN")
        elif key == "Change":
            fields[key] = value.get("error") or value["stage"]
            fields["Targets"] = switch_probe.ranges(value["targets"]) or "none"
            for stage in ("applied", "saved", "verified"):
                fields[stage] = value[stage]
            if value.get("error"):
                levels.append("ERROR")
        elif key in GOOD and value:
            bad = unknown = 0
            for name, state in value.items():
                token = str(state or "unknown").lower()
                if token in ("unknown", "na", "n/a"):
                    level = "UNKNOWN"
                    unknown += 1
                elif token in GOOD[key]:
                    level = "OK"
                else:
                    level = "WARN"
                    bad += 1
                levels.append(level)
                details.append((level, key, name, state or "NA"))
            total = len(value)
            good = total - bad - unknown
            if key == "UPHY":
                fields.update(UPHY=f"{good}/{total}", Total=total, Enabled=good,
                              Disabled=bad, Unknown=unknown)
            elif key in ("AppRunning", "Partition"):
                fields[key] = f"{good}/{total}"
            else:
                fields[key] = bad if not unknown else f"{bad}+{unknown}NA"
        elif value is None or value == "" or value == {}:
            fields[key] = "NA"
            levels.append("UNKNOWN")
        else:
            fields[key] = value
            if key == "Health" and str(value).lower() not in ("ok", "healthy"):
                levels.append("CRITICAL" if str(value).lower() in ("critical", "failed") else "WARN")
            if key in ("RIP", "HealthNG", "IB_TIMEOUT") and value:
                levels.append("WARN")
    return max(levels, key=LEVELS.index), fields, details


def window(value):
    match = re.fullmatch(r"([1-9]\d{0,3})([mhd])", value)
    if not match:
        raise NodetoolsError("use --since 30m, 24h or 2d")
    seconds = int(match[1]) * {"m": 60, "h": 3600, "d": 86400}[match[2]]
    if seconds > 31 * 86400:
        raise NodetoolsError("maximum log window is 31 days")
    return seconds


def run(args, options, hosts):
    if not hosts or not (args.noderange or args.group or args.all):
        raise NodetoolsError("select NVSwitch hosts with HOSTS, --group or --all")
    checks = getattr(args, "check", "uphy").split(",")
    if checks == ["all"]:
        checks = CHECKS
    if set(checks) - set(CHECKS):
        raise NodetoolsError("unknown check; choose " + ",".join(CHECKS))
    action = getattr(args, "action", "status")
    dry = getattr(args, "dry_run", False)
    if dry and action != "enable":
        raise NodetoolsError("--dry-run requires enable")
    if options.jobs < 1:
        raise NodetoolsError("--jobs must be positive")
    seconds = window(getattr(args, "since", "24h"))
    session = copy.copy(options)
    session.debug = False
    if args.node_timeout is None and "uphy" in checks:
        session.node_timeout = max(300, options.node_timeout)
    session.timeout = session.node_timeout
    params = (checks, seconds, max(0, session.timeout - 3), options.timeout, action, dry)
    source = inspect.getsource(switch_probe)

    def query(host):
        # Per-host overrides are data only, never executable command fragments.
        expected = host.get("nvswitch_acp_count") or ""
        apps = host.get("nvswitch_expected_apps") or ""
        if expected and not re.fullmatch(r"[1-9][0-9]{0,3}", str(expected)):
            return {}, "invalid nvswitch_acp_count"
        arguments = params + (int(expected or 0),)
        script = source + "\nprint(json.dumps(collect(*%r)))\n" % (arguments,)
        if options.debug:
            print(f"{host.name}: NVOS {action}, checks={checks}, node timeout={session.timeout}",
                  file=sys.stderr)
        try:
            result = ssh.run(host, session, "python3 -", time.monotonic() + session.timeout,
                             input_text=script, query_label="NVOS " + action)
            if result.returncode:
                return {}, "SSH/probe exit " + str(result.returncode)
            data = json.loads(result.stdout)
            if not isinstance(data, dict) or not data:
                return {}, "empty probe response"
            if apps and "AppRunning" in data:
                for app in str(apps).split(","):
                    if app.strip():
                        data["AppRunning"].setdefault(app.strip(), "missing")
            return data, None
        except (ValueError, OSError, NodetoolsError) as exc:
            return {}, str(exc)

    code = 0
    workers = options.jobs if args.jobs else min(options.jobs, 9)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(query, hosts))
    versions = {d["Version"] for d, _ in results if d.get("Version")}
    for host, (data, error) in zip(hosts, results):
        level, fields, details = summarize(data)
        if len(versions) > 1 and data.get("Version"):
            fields["VersionMismatch"] = True
            level = max(level, "WARN", key=LEVELS.index)
        if data.get("Change", {}).get("applied"):
            fields["FollowUp"] = "check platform GPU reset or compute reboot requirements"
        if error and action == "enable" and not dry:
            error += " (configuration outcome unknown; inspect before retry)"
        if error:
            level, fields = "ERROR", {"reason": error}
        if level != "OK":
            code = 1
        elif args.errors_only:
            continue
        if args.format == "json":
            print(json.dumps(dict(node=host.name, command=args.command, status=level,
                                  summary=fields, checks=data, error=error or data.get("Change", {}).get("error"))), flush=True)
        else:
            print(host.name + ": " + ",".join([level] + [f"{k}:{v}" for k, v in fields.items()]))
            if args.details:
                for status, key, name, state in details:
                    if not args.errors_only or status != "OK":
                        print(f"{host.name}: {key},{name},{state}")
    return code
