"""Entry point wiring: parse args, load inventory, run capabilities."""

import concurrent.futures
import json
import math
import os
import signal
import sys
import time
from datetime import datetime, timezone

from . import alive, bak, fan_profiles, hostlist, reach
from .arguments import (
    INFO_COMMANDS,
    NODE_PROGRAMS,
    SENSOR_COMMANDS,
    normalize_command,
    parse_args,
)
from .caps.monitor import estimate_settings
from .config import (
    DEFAULT_INVENTORY,
    DEFAULT_JOBS,
    DEFAULT_NODE_TIMEOUT,
    DEFAULT_REDFISH_TIMEOUT,
    DEFAULT_SUMMARY,
    DEFAULT_TIMEOUT,
    ROLE_LABELS,
    ROLE_ORDER,
    VERSION,
)
from . import console
from .diagnostics import debug
from .errors import NodetoolsError
from .inventory import Inventory
from .report import TrayCSV, emit_timeout, format_inlet_temperature, render
from .subjects import netboot
from .subjects.vm import image_source
from .runtime import InfoRunner, Runner, Scanner, is_info_read

_READ_WORDS = ("", "status", "check", "read")

# These commands have useful behavior with no arguments.
_BARE_COMMANDS = ("nodelist", "bak")


def _inventory_path(explicit):
    return (
        explicit
        or os.environ.get("NODETOOLS_INVENTORY")
        or DEFAULT_INVENTORY
    )


class Options:
    def __init__(self, args):
        self.jobs = getattr(args, "jobs", None)
        self.timeout = getattr(args, "timeout", None)
        self.timeout_explicit = self.timeout is not None
        self.node_timeout = None
        self.summary = False
        self.action = None
        self.inlet_target = getattr(args, "target", None)
        self.inlet_tolerance = getattr(args, "tolerance", None)
        self.details = getattr(args, "details", False)
        self.gpu = getattr(args, "gpu", False)
        self.tasks = getattr(args, "tasks", False)
        self.bios_updates = getattr(args, "bios_updates", None)
        self.sensors = getattr(args, "sensors", False)
        self.bios_dry_run = getattr(args, "dry_run", False)
        self.image = getattr(args, "image", None)
        self.vm_capture = getattr(args, "vm_capture", None)
        self.vm_client_ip = getattr(args, "vm_client_ip", None)
        self.vm_ingress = getattr(args, "vm_ingress", None)
        self.vm_gateway = getattr(args, "vm_gateway", None)
        self.vm_user = getattr(args, "vm_user", None)
        self.vm_password = getattr(args, "vm_password", None)
        self.user = getattr(args, "user", None)
        self.password = getattr(args, "password", None)
        self.ipmi_env = getattr(args, "ipmi_env", False)
        self.no_cache = getattr(args, "no_cache", False)
        self.clear = getattr(args, "clear", False)
        self.debug = getattr(args, "debug", False)
        self.console = getattr(args, "console", False)
        self.cipher = getattr(args, "cipher", None)
        self.reconnect = getattr(args, "reconnect", None)
        self.reconnect_attempts = getattr(args, "reconnect_attempts", None)
        self.reconnect_delay = getattr(args, "reconnect_delay", None)
        self.log_file = getattr(args, "log_file", None)
        self.log_dir = getattr(args, "log_dir", "logs")
        self.no_log = getattr(args, "no_log", False)


def _apply_redfish_defaults(options, inv):
    options.redfish_timeout = inv.default(
        "redfish_timeout", inv.default("timeout", DEFAULT_REDFISH_TIMEOUT)
    )
    options.redfish_connect_timeout = inv.default("redfish_connect_timeout", None)


def _apply_defaults(options, inv, args):
    _apply_redfish_defaults(options, inv)
    options.jobs = args.jobs if args.jobs is not None else int(
        inv.default("jobs", DEFAULT_JOBS)
    )
    options.timeout = args.timeout if args.timeout is not None else float(
        inv.default("timeout", DEFAULT_TIMEOUT)
    )
    node_timeout = getattr(args, "node_timeout", None)
    options.node_timeout_default = node_timeout is None and inv.default("node_timeout", None) is None
    options.node_timeout = node_timeout if node_timeout is not None else float(
        inv.default("node_timeout", DEFAULT_NODE_TIMEOUT)
    )
    for label, value in (("timeout", options.timeout), ("node_timeout", options.node_timeout)):
        if not math.isfinite(value) or value <= 0:
            raise NodetoolsError("{} must be a finite positive number".format(label))
    summary = getattr(args, "summary", None)
    options.summary = (
        summary if summary is not None else inv.default_bool("summary", DEFAULT_SUMMARY)
    )


def _cmd_inventory(args):
    if args.inventory_command == "platforms":
        from .support import show
        return show(args)
    if args.inventory_command == "import":
        from .inventory_import import import_hostslist

        path = args.output
        source = args.source
        additions, registered, conflicts = import_hostslist(
            source, path, apply=True, passwd_file=args.passwd_file, oem=args.oem,
            platform=args.platform, gpu=args.gpu)
        for group, entries in additions.items():
            for name, address in entries:
                suffix = f" host={address}" if address is not None else ""
                print(f"+ [{group}] {name}{suffix}")
        for conflict in conflicts:
            print(f"Kept existing {conflict}")
        verb = "Added"
        rows = [address for entries in additions.values() for _, address in entries]
        memberships = rows.count(None)
        print(f"{verb} {len(rows) - memberships}; already present {registered}; conflicts {len(conflicts)}.")
        print(f"{verb} {memberships} group memberships.")
        print(f"Wrote {path} with credentials (mode 0600).")
        return 0
    if args.inventory_command == "show":
        path = _inventory_path(args.inventory_file)
        inv = Inventory.from_file(path)
        print("inventory: {} ({} hosts)".format(path, len(inv.order)))
        for group, names in inv.groups.items():
            print("  [{}] {} hosts".format(group, len(names)))
        for name in inv.order:
            host = inv.get(name)
            print("  {} role={} platform={} oem={} host={}".format(
                name, host.role, host.get("platform") or "auto", host.get("oem") or "auto",
                host.address or "-",
            ))
        return 0
    print("usage: nodetools inventory {platforms|import|show}", file=sys.stderr)
    return 2


def _select(args, inv, default_all=False):
    selectors = getattr(args, "selector", [])
    groups = getattr(args, "group", [])
    all_ = getattr(args, "all", False)
    if default_all and not (selectors or groups):
        all_ = True
    hosts = inv.select(selectors=selectors, groups=groups, all_=all_)
    debug(getattr(args, "debug", False), "selection", "selected {} host(s)".format(len(hosts)))
    return hosts


def _role_hosts(args, inv, role):
    """Resolve hosts for a role-prefixed command, filtered to that role.

    With no selectors, include every inventory host with this role, including
    hosts in custom groups. Explicit selections are narrowed to the role.
    """
    nrange = getattr(args, "noderange", None)
    selectors = [nrange] if nrange else []
    groups = list(getattr(args, "group", []))
    all_ = getattr(args, "all", False)
    if not (selectors or groups or all_):
        kept = [host for host in inv.hosts.values() if host.role == role]
        debug(getattr(args, "debug", False), "selection", "{}: {} host(s)".format(role, len(kept)))
        return kept
    hosts = inv.select(selectors=selectors, groups=groups, all_=all_)
    kept = [host for host in hosts if host.role == role]
    if len(kept) != len(hosts):
        print(
            "nodetools: skipped {} host(s) not of role {}".format(
                len(hosts) - len(kept), role
            ),
            file=sys.stderr,
        )
    debug(getattr(args, "debug", False), "selection", "{}: {} host(s)".format(role, len(kept)))
    return kept


def _cmd_list(args):
    inv = Inventory.from_file(_inventory_path(args.inventory))
    hosts = _select(args, inv, default_all=True)
    if not hosts:
        print("nodetools: no hosts selected", file=sys.stderr)
        return 1
    if args.long:
        for host in hosts:
            print("{}: {} {}".format(host.name, host.role, host.address or "-"))
        return 0
    if args.by_group:
        selected = {host.name for host in hosts}
        groups = args.group or inv.groups
        for group in dict.fromkeys(groups):
            names = [name for name in inv.members(group) if name in selected]
            if names:
                print("%15s: %s" % (group, hostlist.compact(names)))
        return 0
    by_role = {}
    for host in hosts:
        by_role.setdefault(host.role, []).append(host.name)
    for role in ROLE_ORDER:
        if role in by_role:
            print(
                "%15s: %s"
                % (ROLE_LABELS.get(role, role), hostlist.compact(by_role.pop(role)))
            )
    for role in sorted(by_role):
        print(
            "%15s: %s"
            % (ROLE_LABELS.get(role, role), hostlist.compact(by_role[role]))
        )
    return 0


def _cmd_ping(args):
    if not math.isfinite(args.ping_timeout) or args.ping_timeout <= 0:
        raise NodetoolsError("--ping-timeout must be a finite positive number")
    inv = Inventory.from_file(_inventory_path(args.inventory))
    hosts = _select(args, inv, default_all=True)
    if not hosts:
        print("nodetools: no hosts selected", file=sys.stderr)
        return 1
    jobs = max(1, args.jobs or int(inv.default("jobs", DEFAULT_JOBS)))

    def probe(host):
        if not host.address:
            return host, "No BMC IP found"
        reachable = reach.ping(host.address, timeout=args.ping_timeout)
        debug(getattr(args, "debug", False), "icmp:" + host.name,
              "{} timeout={}s reachable={}".format(host.address, args.ping_timeout, reachable))
        return host, "BMC pingable" if reachable else "BMC unreachable"

    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        if args.format == "json" or args.long:
            pending = [pool.submit(probe, host) for host in hosts]
            for future in concurrent.futures.as_completed(pending):
                host, message = future.result()
                if args.format == "json":
                    state = "no_data" if not host.address else "ok" if message == "BMC pingable" else "unreachable"
                    _write_json(_record("nodeping", host.name, host.role, state,
                                        reachable=None if state == "no_data" else state == "ok"))
                else:
                    print("{}: {}".format(host.name, message), flush=True)
            return 0
        results = list(pool.map(probe, hosts))

    groups = {}
    for host, message in results:
        groups.setdefault(message, []).append(host.name)
    for message in sorted(groups):
        print("----------------")
        print(hostlist.compact(groups[message]))
        print("----------------")
        print(message)
    return 0


def _json_value(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    return value


def _write_json(record):
    print(json.dumps(_json_value(record), ensure_ascii=False, allow_nan=False), flush=True)


def _record(command, node, role, status, **data):
    return {"schema_version": 1, "node": node, "command": command, "role": role, "status": status, **data}


def _cmd_alive(args):
    if not math.isfinite(args.probe_timeout) or args.probe_timeout <= 0:
        raise NodetoolsError("--probe-timeout must be finite and positive")
    if not 1 <= args.ssh_port <= 65535:
        raise NodetoolsError("--ssh-port must be between 1 and 65535")
    inv = Inventory.from_file(_inventory_path(args.inventory))
    options = Options(args)
    _apply_defaults(options, inv, args)
    hosts = _role_hosts(args, inv, "compute")
    if not hosts:
        raise NodetoolsError("no compute hosts selected")
    slurm = alive.slurm_states(options.timeout) if args.slurm else None

    def probe(host):
        return alive.collect(host, options, args.probe_timeout, args.ssh_port, slurm)

    unhealthy = False
    previous_handler = signal.signal(signal.SIGINT, _interrupt_sensor_query)
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, options.jobs)) as pool:
            pending = [pool.submit(probe, host) for host in hosts]
            for task in concurrent.futures.as_completed(pending):
                result = task.result()
                failed = result["status"] != "ok"
                unhealthy |= failed
                if args.errors_only and not failed:
                    continue
                if args.format == "json":
                    _write_json(result)
                    continue
                checks = result["checks"]
                state = checks["power"]["state"] or checks["power"]["status"]
                text = (f"BMC={checks['bmc_ping']} Power={state} Host={checks['host_ping']} "
                        f"SSH={checks['ssh']}")
                if "slurm" in checks:
                    text += f" Slurm={checks['slurm']['state'] or checks['slurm']['status']}"
                print(f"{result['node']}: {text}", flush=True)
    finally:
        signal.signal(signal.SIGINT, previous_handler)
    return int(unhealthy)


def _cmd_bak(args):
    def display(stream):
        if args.key_value and args.bak_mode is None:
            bak.compare_fields(stream)
        elif args.bak_mode is None or args.key_value:
            lines = list(stream)
            bak.collect_text(lines, args.bak_mode or "similar")
            bak.compare_fields(lines, table=True, autodetect=not args.key_value)
        else:
            bak.collect_text(stream, args.bak_mode)

    try:
        if args.file == "-":
            display(sys.stdin)
        else:
            with open(args.file, encoding="utf-8") as stream:
                display(stream)
    except (OSError, UnicodeError) as exc:
        raise NodetoolsError(f"bak: {exc}") from exc
    return 0


def _cmd_scan(args):
    if not (args.selector or args.group or args.all):
        print("usage: nodetools scan <host> [<host> ...] [--clear]", file=sys.stderr)
        return 2
    inv = Inventory.from_file(_inventory_path(args.inventory))
    options = Options(args)
    _apply_defaults(options, inv, args)
    hosts = _select(args, inv)
    if not hosts:
        print("nodetools: no hosts selected", file=sys.stderr)
        return 1
    exit_code = 0
    for result in Scanner(options).stream(hosts):
        if not emit_timeout(result["name"], result.get("error")):
            for line in render([result], summary=False, errors_only=False):
                print(line, flush=True)
        if "cache_path" in result:
            path = result["cache_path"]
            message = "cache saved to " + path if path else "cache not written (device identity unavailable)"
            print("{}: {}".format(result["name"], message), flush=True)
        if result.get("error"):
            exit_code = 1
    return exit_code


def _sensor_action_word(args):
    action = getattr(args, "action", None) or getattr(args, "action_opt", None) or ""
    return action.strip().lower()


def _interrupt_sensor_query(signum, frame):
    # A read-only CLI query can exit without waiting for executor teardown.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        os.write(2, b"nodetools: interrupted\n")
    finally:
        os._exit(130)


def _json_readings(result):
    readings = []
    for item in result.get("readings", []):
        fields = dict(item)
        value = fields.get("value")
        if value in ("", "NA", "N/A"):
            fields["value"] = None
        if result["cap"] in ("temp", "inlet", "fan") and isinstance(fields.get("value"), str):
            try:
                fields["value"] = float(fields["value"])
            except ValueError:
                pass
        if result["cap"] in ("temp", "inlet"):
            fields.setdefault("unit", "C")
        readings.append(fields)
    return readings


def _cmd_sensor(args):
    command = normalize_command(args.command)
    role, capability = SENSOR_COMMANDS[command]
    action = _sensor_action_word(args)
    json_output = args.format == "json"
    policy = command == "nodepsu" and action == "policy"
    mode = getattr(args, "policy_mode", None)
    change = policy and mode is not None
    if command == "nodepsu":
        if args.action and args.action_opt:
            raise NodetoolsError("specify only one PSU action")
        if (mode is not None and not policy) or (not policy and action not in _READ_WORDS):
            raise NodetoolsError("PSU hardware status is read-only. For policies use nodepsu NODE policy --help")
        if args.dry_run and not change:
            raise NodetoolsError("--dry-run requires nodepsu NODE policy MODE")
        if getattr(args, "policy_help", False) and (not policy or mode or json_output or not args.noderange):
            raise NodetoolsError("use nodepsu NODE policy --help")
        if policy and (args.details or args.summary or args.errors_only):
            raise NodetoolsError("PSU policy requires normal or JSON output")
    if json_output and action not in _READ_WORDS and not (policy and not change):
        raise NodetoolsError("--json is available for read-only sensor queries")
    if action not in _READ_WORDS and not policy:
        if capability != "fan" or role == "nvswitch":
            raise NodetoolsError("{} is read-only; use status or check".format(command))
        if action not in fan_profiles.ACTIONS:
            raise NodetoolsError("invalid fan action {!r}".format(action))
    inv = Inventory.from_file(_inventory_path(args.inventory))
    options = Options(args)
    options.psu_mode = policy and not change
    options.policy_help = getattr(args, "policy_help", False)
    options.action = mode if policy else (None if action in _READ_WORDS else action)
    options.fan_dry_run = capability == "fan" and getattr(args, "dry_run", False)
    options.apply_policy = change and not args.dry_run
    profile_path = getattr(args, "fan_profiles", None)
    if (options.fan_dry_run or profile_path) and options.action is None:
        raise NodetoolsError("--fan-profiles and --dry-run require a fan control action")
    options.fan_profiles = fan_profiles.load(profile_path, local=True) if profile_path else None
    if command == "nodefan" and options.details and options.action is not None:
        raise NodetoolsError("--details requires a read-only fan query")
    fan_speeds = (
        command == "nodefan" and action in ("", "status", "read") and not args.errors_only and not options.details
    )
    _apply_defaults(options, inv, args)

    simple_inlet = (
        capability == "inlet" and action in ("", "status", "read")
        and not (options.summary or args.errors_only)
    )

    hosts = _role_hosts(args, inv, role)
    if not hosts:
        print(
            "nodetools: no {} hosts selected".format(role), file=sys.stderr
        )
        return 1

    exit_code = 0
    if change and (len(hosts) != 1 or not args.noderange):
        raise NodetoolsError("select one host for PSU policy control")
    runner = Runner(capability, options)
    previous_handler = None
    if options.action is None or options.fan_dry_run:
        previous_handler = signal.signal(signal.SIGINT, _interrupt_sensor_query)
    try:
        for result in runner.stream(hosts):
            if json_output:
                status = alive.error_status(result.get("error"))
                readings = _json_readings(result)
                if status == "ok" and not any(item.get("value") is not None for item in readings):
                    status = "no_data"
                if not args.errors_only or status != "ok" or any(
                    str(item.get("health", "")).casefold() not in ("ok", "normal") for item in readings
                ):
                    _write_json(_record(command, result["name"], role, status,
                                        readings=readings, error=result.get("error")))
            elif result.get("policy_plan"):
                print("{}: {}".format(result["name"], result["policy_plan"]), flush=True)
            elif policy and not result.get("error"):
                print(result["name"] + ": " + ", ".join(
                    "{}={}".format(row["id"], row["value"]) for row in result["readings"]), flush=True)
            elif result.get("fan_plan"):
                for line in result["fan_plan"]:
                    print("{}: {}".format(result["name"], line), flush=True)
            elif simple_inlet:
                print(format_inlet_temperature(result), flush=True)
                if result.get("error"):
                    print("{}: ERROR {}".format(result["name"], result["error"]), file=sys.stderr)
            elif not (options.action is None and not result.get("readings")
                      and emit_timeout(result["name"], result.get("error"))):
                if fan_speeds and not options.summary and not result.get("error") and not result.get("notice"):
                    from .report import fan_display_rows
                    if not any(row.get("value") not in (None, "", "NA") for row in fan_display_rows(result)):
                        unit = result.get("fan_display_unit", "RPM")
                        print(f"{result['name']}: missing {unit} fan readings", file=sys.stderr)
                        exit_code = 1
                for line in render(
                    [result], summary=options.summary, errors_only=args.errors_only,
                    details=getattr(args, "details", False), fan_speeds=fan_speeds,
                ):
                    print(line, flush=True)
            if result.get("error"):
                exit_code = 1
    finally:
        if previous_handler is not None:
            signal.signal(signal.SIGINT, previous_handler)
    return exit_code


def _cmd_monitor(args):
    if args.count < 1 or not math.isfinite(args.interval) or args.interval <= 0:
        raise NodetoolsError("--count and --interval must be positive and finite")
    inv = Inventory.from_file(_inventory_path(args.inventory))
    options = Options(args)
    _apply_defaults(options, inv, args)
    hosts = _role_hosts(args, inv, "compute")
    if not hosts:
        raise NodetoolsError("no compute hosts selected")

    if args.diagnostic:
        if not args.noderange or args.psu_mode or args.gpu_details or args.count != 1:
            raise NodetoolsError("diagnostics require explicit hosts and a single standalone sample")
        options.diagnostic = args.diagnostic
        failed = False
        for result in Runner("monitor", options).stream(hosts):
            if args.format == "json":
                print(json.dumps(result, ensure_ascii=False))
            elif result.get("error"):
                print(result["name"] + ": " + result["error"], file=sys.stderr)
            else:
                for line in result["diagnostics"]:
                    print(result["name"] + ": " + line)
            failed |= bool(result.get("error"))
        return int(failed)

    options.psu_voltage = args.psu_voltage
    options.psu_power_factor = args.psu_power_factor
    for host in hosts:
        estimate_settings(host.vars, options)

    options.monitor_csv = args.format != "json"
    options.psu_mode = args.psu_mode
    options.gpu_details = args.gpu_details
    if options.gpu_details and options.monitor_csv:
        raise NodetoolsError("--gpu-details requires --json")
    runner = Runner("monitor", options)
    table = TrayCSV(sys.stdout, options.psu_mode) if options.monitor_csv else None
    exit_code = 0
    previous_handler = signal.signal(signal.SIGINT, _interrupt_sensor_query)
    try:
        for index in range(args.count):
            timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for result in runner.stream(hosts):
                result.update(timestamp=timestamp, sample=index + 1)
                if table is None:
                    print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)
                else:
                    table.write(result)
                if result["error"]:
                    exit_code = 1
                    if table is not None and not result["error"].startswith(
                            ("NodetoolsError: incomplete monitor data:", "incomplete monitor data:")):
                        print("{}: {}".format(result["name"], result["error"]), file=sys.stderr)
            if index + 1 < args.count:
                time.sleep(args.interval)
    finally:
        signal.signal(signal.SIGINT, previous_handler)
    return exit_code


def _cmd_info(args):
    command = normalize_command(args.command)
    role, subject = INFO_COMMANDS[command]
    options = Options(args)
    action = (
        getattr(args, "action", None) or getattr(args, "action_opt", None) or ""
    ).strip().lower()
    if subject == "boot":
        from .subjects.boot import TARGETS
        if action not in TARGETS:
            raise NodetoolsError("nodeboot requires an explicit action: pxe, disk, bios or cdrom")
    json_power = command == "nodepower" and args.format == "json"
    if json_power and action not in _READ_WORDS:
        raise NodetoolsError("--json is available for nodepower status only")
    if subject == "eventlog" and role != "compute" and action == "hmc":
        raise NodetoolsError("the hmc action is only available for compute trays (nodeeventlog)")
    if command == "pseventlog" and action == "bmc":
        raise NodetoolsError("pseventlog uses status to read the event log")
    options.action = None if action in _READ_WORDS else action
    explicit_targets = args.noderange or args.group or args.all
    if options.bios_updates and (action or not explicit_targets):
        raise NodetoolsError("nodebios --set requires explicit targets and cannot be combined with an action")
    if subject == "bios":
        options.boot_order = args.boot_order
        if args.boot_order is not None and action != "apply":
            raise NodetoolsError("--boot-order requires nodebios NODE apply")
        if action == "apply" and not args.noderange:
            raise NodetoolsError("nodebios apply requires one explicit node")
        if options.bios_dry_run and action not in ("opt", "base", "apply", "bf3"):
            raise NodetoolsError("--dry-run requires nodebios NODE opt or base or apply")
        if options.bios_dry_run and action == "base" and not explicit_targets:
            raise NodetoolsError("nodebios base --dry-run requires explicit targets")
        if action == "opt" and not explicit_targets:
            raise NodetoolsError("nodebios opt requires explicit targets")
    if subject == "netboot":
        if action == "status":
            options.action = action
        options.netboot_filters = netboot.normalize_filters(
            {key: getattr(args, key, None) for key in netboot.FILTERS}
        )
        options.netboot_family = args.family
        options.netboot_dry_run = args.dry_run
        if action in ("prefer", "pxe") and not explicit_targets:
            raise NodetoolsError("nodenetboot {} requires explicit targets".format(action))
        if action == "prefer" and not options.netboot_filters:
            raise NodetoolsError("nodenetboot prefer requires a NIC selector")
        if args.dry_run and action != "prefer":
            raise NodetoolsError("--dry-run requires nodenetboot prefer")
        if action == "pxe" and (options.netboot_filters or options.netboot_family):
            raise NodetoolsError("use prefer to select specific PXE ports")
    if subject == "vm":
        diagnosis_options = (options.vm_capture, options.vm_client_ip, options.vm_ingress, options.vm_gateway)
        if action == "diagnose":
            from .vm_diagnostics import validate
            image_source(options, "http", "https")
            validate(options)
        elif any(value is not None for value in diagnosis_options):
            raise NodetoolsError("network diagnosis options require nodevm NODE diagnose URL")
    if subject == "vm" and action in ("mount", "insert", "stop"):
        image_source(options)
    inv = Inventory.from_file(_inventory_path(args.inventory))
    _apply_defaults(options, inv, args)

    hosts = _role_hosts(args, inv, role)
    if not hosts:
        print("nodetools: no {} hosts selected".format(role), file=sys.stderr)
        return 1

    if subject == "vm" and options.vm_capture is not None and len(hosts) != 1:
        raise NodetoolsError("--capture requires exactly one node")
    if subject == "bios" and action == "apply" and len(hosts) != 1:
        raise NodetoolsError("nodebios apply requires exactly one node")
    if subject == "netboot":
        options.netboot_count = len(hosts)
    exit_code = 0
    if role == "compute" and subject in ("power", "boot"):
        if subject == "power" and action == "reseat":
            if args.backend:
                raise NodetoolsError("reseat uses the vendor adapter; omit --backend")
        else:
            options.backend = args.backend or "ipmi"
            options.diagnose_ipmi = subject == "power" and not args.backend and len(hosts) == 1
        if getattr(options, "backend", None) == "ipmi" and not is_info_read(subject, options):
            addresses = {}
            for host in inv.hosts.values():
                if host.address:
                    addresses[host.address] = addresses.get(host.address, 0) + 1
            options.shared_bmc_addresses = {addr for addr, count in addresses.items() if count > 1}
    runner = InfoRunner(subject, options)
    plans = {}
    for result in runner.stream(hosts):
        plan = result.get("netboot_plan")
        if plan is not None:
            plans[result["name"]] = plan
        if subject == "vm" and action == "diagnose":
            for line in result.get("lines", []):
                print(line, flush=True)
            if result.get("error"):
                print("{}: ERROR {}".format(result["name"], result["error"]), flush=True)
        elif json_power:
            status, state = alive.power_status(result)
            if not args.errors_only or status != "ok":
                _write_json(_record(command, result["name"], role, status,
                                    power_state=state, error=result.get("error")))
        elif plan is None or args.dry_run:
            if not (is_info_read(subject, options) and not result.get("lines")
                    and emit_timeout(result["name"], result.get("error"))):
                for line in render([result], summary=False, errors_only=args.errors_only):
                    print(line, flush=True)
        if result.get("error"):
            exit_code = 1
    if subject == "netboot" and action == "prefer" and not args.dry_run:
        if exit_code or len(plans) != len(hosts):
            print("nodenetboot: preflight failed; batch was not changed", file=sys.stderr)
            return 1
        options.netboot_plans = plans
        for result in runner.stream(hosts):
            for line in render([result], summary=False, errors_only=args.errors_only):
                print(line, flush=True)
            if result.get("error"):
                exit_code = 1
    return exit_code



def _cmd_console(args):
    inv = Inventory.from_file(_inventory_path(args.inventory))
    options = Options(args)
    _apply_defaults(options, inv, args)
    hosts = _role_hosts(args, inv, "compute")
    if not hosts:
        print("nodetools: no compute hosts selected", file=sys.stderr)
        return 1
    if args.ssh:
        if args.action != "open" or len(hosts) != 1:
            raise NodetoolsError("SSH SOL requires open and exactly one host; exit from the SSH session to close it")
        if options.console:
            if options.reconnect is None:
                options.reconnect = True
            return console.attach(hosts[0], options, ssh=True)
        return console.open_ssh(hosts[0], options)
    if args.action == "close":
        return console.close_all(hosts, options)
    if options.console:
        if len(hosts) != 1:
            print(
                "nodetools: --console requires exactly one node", file=sys.stderr
            )
            return 2
        if options.reconnect is None:
            options.reconnect = True
        return console.attach(hosts[0], options)
    if len(hosts) > 1:
        print(
            "nodetools: open supports one node; using {}".format(hosts[0].name),
            file=sys.stderr,
        )
    return console.open_one(hosts[0], options)


def main(argv=None):
    management_commands = ("nodetask", "nodebmc", "nodefru")
    if argv is None:
        argv = sys.argv[1:]
        program = os.path.basename(sys.argv[0])
        if program == "nodefw" or program in management_commands or program in NODE_PROGRAMS:
            argv = [program] + list(argv)
    if argv and argv[0] == "__complete":
        from .completion import complete_words
        return complete_words(argv[1:])
    if argv and argv[0] == "nodeos":
        from . import os_cli
        return os_cli.main(argv[1:])
    if argv and argv[0] == "nodefw":
        from . import firmware_cli

        return firmware_cli.main(argv[1:], "nodefw")
    if argv and argv[0] in management_commands:
        from . import management_cli

        return management_cli.main(argv[1:], argv[0])
    policy_help = (len(argv) >= 4 and argv[0] == "nodepsu" and argv[-2] == "policy"
                   and argv[-1] in ("-h", "--help", "--help-zh"))
    args = parse_args(argv[:-1] if policy_help else argv)
    args.policy_help = argv[-1] if policy_help else False
    if getattr(args, "version", False) and not args.command:
        print("nodetools {}".format(VERSION))
        return 0
    if not args.command:
        parse_args(["--help"])
        return 2
    command = normalize_command(args.command)
    if len(argv) == 1 and command not in _BARE_COMMANDS:
        # Bare call: show this command's help and exit 0 (help, not an error).
        try:
            parse_args([args.command, "--help"])
        except SystemExit:
            pass
        return 0
    if getattr(args, "debug", False):
        debug(True, "nodetools", "command={}".format(command))
        if command not in ("bak", "redfish", "completion") and (command != "inventory" or args.inventory_command == "show"):
            debug(True, "inventory", "load {!r}".format(_inventory_path(getattr(args, "inventory", None))))
    try:
        if command == "completion":
            from .completion import run
            return run(args.action)
        if command == "inventory":
            return _cmd_inventory(args)
        if command == "nodelist":
            return _cmd_list(args)
        if command == "nodeping":
            return _cmd_ping(args)
        if command == "nodealive":
            return _cmd_alive(args)
        if command == "bak":
            return _cmd_bak(args)
        if command == "redfish":
            from . import redfish_cli

            if args.snapshot_command == "dump":
                return redfish_cli.dump(args)
            return redfish_cli.replay(args)
        if command == "scan":
            return _cmd_scan(args)
        if command == "nodeconsole":
            return _cmd_console(args)
        if command == "nodemon":
            return _cmd_monitor(args)
        if command in ("nvswhc", "nvswuphy"):
            from . import switch_cli
            inv = Inventory.from_file(_inventory_path(args.inventory))
            options = Options(args)
            _apply_defaults(options, inv, args)
            return switch_cli.run(args, options, _role_hosts(args, inv, "nvswitch"))
        if command in INFO_COMMANDS:
            return _cmd_info(args)
        if command in SENSOR_COMMANDS:
            return _cmd_sensor(args)
        print("nodetools: unknown command {!r}".format(args.command), file=sys.stderr)
        return 2
    except NodetoolsError as exc:
        print("nodetools: {}".format(exc), file=sys.stderr)
        return 1
