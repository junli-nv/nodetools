"""Device reads, writes, monitoring and console commands."""

import json
import math
import signal
import sys
import time
from datetime import datetime, timezone
from nodetools_runtime.commands import alive
from nodetools_runtime.core import fan_profiles
from nodetools_runtime.commands.arguments import INFO_COMMANDS, SENSOR_COMMANDS, normalize_command
from nodetools_runtime.caps.monitor import estimate_settings
from nodetools_runtime.commands import console
from nodetools_runtime.errors import NodetoolsError
from nodetools_runtime.core.inventory import Inventory
from nodetools_runtime.core.report import TrayCSV, emit_timeout, format_inlet_temperature, render
from nodetools_runtime.subjects import netboot
from nodetools_runtime.subjects.vm import image_source
from nodetools_runtime.core.runtime import InfoRunner, Runner, is_info_read
from nodetools_runtime.commands.context import Options, _apply_defaults, _interrupt_sensor_query, _inventory_path, _record, _role_hosts, _write_json, _READ_WORDS


def _sensor_action_word(args):
    action = getattr(args, "action", None) or getattr(args, "action_opt", None) or ""
    return action.strip().lower()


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
                    from nodetools_runtime.core.report import fan_display_rows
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
        from nodetools_runtime.subjects.boot import TARGETS
        if action not in TARGETS and action != "clear":
            raise NodetoolsError("nodeboot requires an explicit action: pxe, disk, bios, cdrom or clear")
        options.boot_mode = getattr(args, "boot_mode", "auto")
        if options.boot_mode != "auto" and action in ("bios", "clear"):
            raise NodetoolsError("--mode uefi or legacy requires pxe, disk or cdrom")
        options.boot_persistent = getattr(args, "persistent", False)
        if options.boot_persistent and action in ("bios", "clear"):
            raise NodetoolsError("--persistent requires pxe, disk or cdrom")
        if (options.boot_persistent or action == "clear") and args.backend != "redfish":
            raise NodetoolsError("--persistent and clear require --backend redfish")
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
            raise NodetoolsError("nodebios apply requires explicit node names or ranges")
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
            from nodetools_runtime.commands.vm_diagnostics import validate
            image_source(options, "http", "https")
            validate(options)
        elif any(value is not None for value in diagnosis_options):
            raise NodetoolsError("network diagnosis options require nodevm NODE diagnose URL")
    if subject == "vm" and (action in ("mount", "insert") or (action == "stop" and options.image)):
        image_source(options)
    inv = Inventory.from_file(_inventory_path(args.inventory))
    _apply_defaults(options, inv, args)

    hosts = _role_hosts(args, inv, role)
    if not hosts:
        print("nodetools: no {} hosts selected".format(role), file=sys.stderr)
        return 1

    if subject == "vm" and options.vm_capture is not None and len(hosts) != 1:
        raise NodetoolsError("--capture requires exactly one node")
    if subject == "netboot":
        options.netboot_count = len(hosts)
    exit_code = 0
    if subject == "bios" and action == "apply" and len(hosts) > 1:
        from collections import Counter
        addresses = Counter(h.address.casefold() for h in hosts if h.address)
        unique = []
        for host in hosts:
            if host.address and addresses[host.address.casefold()] > 1:
                print(f"{host.name}: ERROR duplicate BMC address in apply selection", flush=True)
                exit_code = 1
            else:
                unique.append(host)
        hosts = unique
        if not hosts:
            return exit_code
    if role == "compute" and subject in ("power", "boot"):
        if subject == "power" and action == "reseat":
            if args.backend:
                raise NodetoolsError("reseat uses the vendor adapter; omit --backend")
        else:
            options.backend = args.backend or "ipmi"
            if subject == "boot":
                options.boot_default_backend = args.backend is None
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
