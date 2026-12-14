"""Self-contained NVOS probe sent to python3 on stdin, without installing files."""

import concurrent.futures
import datetime
import glob
import gzip
import json
import re
import subprocess
import time


def execute(args, deadline, timeout):
    remaining = min(timeout, deadline - time.monotonic())
    if remaining <= 0:
        return None
    try:
        result = subprocess.run(args, capture_output=True, text=True, errors="replace",
                                timeout=remaining, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def show(query, deadline, timeout):
    raw = execute(["nv", "show", *query.split(), "-o", "json"], deadline, timeout)
    try:
        data = json.loads(raw or "null")
        return data if isinstance(data, dict) and "error" not in data else None
    except ValueError:
        return None


def interfaces(data):
    return {k: v for k, v in (data or {}).items() if re.fullmatch(r"acp[1-9][0-9]*", k)}


def modes(ports, deadline, timeout):
    def read(port):
        data = show("fae interface " + port + " link phy-recovery", deadline, timeout)
        mode = str((data or {}).get("serdes-eq-mode", "")).lower()
        return {"enable": "enabled", "enabled": "enabled", "disable": "disabled",
                "disabled": "disabled"}.get(mode, "unknown")

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(ports, pool.map(read, ports)))


def ranges(ports):
    numbers = sorted(int(port[3:]) for port in ports)
    groups = []
    for n in numbers:
        if groups and groups[-1][1] + 1 == n:
            groups[-1][1] = n
        else:
            groups.append([n, n])
    return ",".join("acp" + str(a) + ("-" + str(b) if a != b else "") for a, b in groups)


def enable(states, dry_run, deadline, timeout):
    targets = [p for p, mode in states.items() if mode == "disabled"]
    plan = dict(targets=targets, applied=False, saved=False, verified=False)
    if not states or set(states.values()) - {"enabled", "disabled"}:
        return dict(plan, error="incomplete port inventory or mode")
    if dry_run:
        return dict(plan, stage="preview")
    if not targets:
        return dict(plan, stage="unchanged", verified=True)
    if deadline - time.monotonic() < 4 * timeout:
        return dict(plan, error="insufficient time for configuration")
    diff = execute(["nv", "config", "diff"], deadline, timeout)
    if diff is None or diff.strip():
        return dict(plan, error="pending configuration or diff unavailable")
    steps = [
        ("staged", ["set", "fae", "interface", ranges(targets), "link",
                    "phy-recovery", "serdes-eq-mode", "enable"]),
        ("applied", ["config", "apply", "-y"]),
        ("saved", ["config", "save"]),
    ]
    for stage, args in steps:
        if execute(["nv", *args], deadline, timeout) is None:
            return dict(plan, error=stage + " failed or timed out; inspect NVOS configuration")
        plan[stage] = True
    states.update(modes(targets, deadline, timeout))
    if set(states.values()) != {"enabled"}:
        return dict(plan, error="post-save verification failed")
    return dict(plan, stage="verified", verified=True)


def log_count(path, pattern, seconds, deadline):
    now = datetime.datetime.now()
    cutoff = now - datetime.timedelta(seconds=seconds)
    count = 0
    files = glob.glob(path + "*")
    if path not in files:
        return None
    try:
        for name in files:
            if not re.fullmatch(re.escape(path) + r"(?:\.\d+)?(?:\.gz)?", name):
                continue
            opener = gzip.open if name.endswith(".gz") else open
            with opener(name, "rt", errors="replace") as stream:
                for line in stream:
                    if time.monotonic() >= deadline:
                        return None
                    if not re.search(pattern, line):
                        continue
                    stamp = datetime.datetime.strptime(str(now.year) + line[:15], "%Y%b %d %H:%M:%S")
                    if stamp > now + datetime.timedelta(days=1):
                        stamp = stamp.replace(year=now.year - 1)
                    count += cutoff <= stamp <= now
    except (OSError, ValueError, EOFError):
        return None
    return count


def collect(checks, seconds, budget, timeout, action, dry_run, expected=0):
    deadline = time.monotonic() + budget
    data = {}

    def query(name):
        return show(name, deadline, timeout)

    if "version" in checks:
        data["Version"] = (query("system version") or {}).get("product-release")
    if "health" in checks:
        data["Health"] = (query("system health") or {}).get("status")
    for key, name, command, field in (
            ("app", "AppRunning", "cluster app running", "status"),
            ("env", "EnvNG", "platform environment", "state"),
            ("partition", "Partition", "sdn partition", "health")):
        if key in checks:
            items = query(command)
            data[name] = {k: v.get(field) if isinstance(v, dict) else None
                          for k, v in (items or {}).items() if not (key == "env" and k == "UID")}
    if "rip" in checks:
        text = execute(["sudo", "-n", "dmesg", "-T"], deadline, timeout)
        data["RIP"] = text.count("RIP:") if text is not None else None
    if "logs" in checks:
        for key, path, pattern in (
                ("IB_TIMEOUT", "/var/log/nmx/nmx-c/nvlsm.log", "IB_TIMEOUT"),
                ("HealthNG", "/var/log/syslog", "healthd:.*EVENT_PUBLISHED.*HEALTH_NOT_OK")):
            data[key] = log_count(path, pattern, seconds, min(deadline, time.monotonic() + timeout))
    if "link" in checks or "uphy" in checks:
        ports = interfaces(query("interface"))
        numbers = sorted(int(p[3:]) for p in ports)
        if not numbers or numbers != list(range(1, (expected or len(numbers)) + 1)):
            data["Inventory"] = "missing or unexpected ACP IDs"
        if "link" in checks:
            links = {}
            for name, row in ports.items():
                link = row.get("link") if isinstance(row, dict) else None
                pair = [link.get(k) for k in ("logical-state", "physical-state")] if isinstance(link, dict) else []
                links[name] = "/".join(pair) if len(pair) == 2 and all(pair) else None
            data["LinkDown"] = links
        if "uphy" in checks:
            data["UPHY"] = modes(sorted(ports, key=lambda p: int(p[3:])), deadline, timeout)
            if action == "enable" and "Inventory" in data:
                data["Change"] = dict(error="incomplete ACP inventory", targets=[],
                                      applied=False, saved=False, verified=False)
            elif action == "enable":
                data["Change"] = enable(data["UPHY"], dry_run, deadline, timeout)
    return data
