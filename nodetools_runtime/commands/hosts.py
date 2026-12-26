"""Host inventory, reachability, scan and comparison commands."""

import concurrent.futures
import math
import signal
import sys
from nodetools_runtime.commands import alive, bak
from nodetools_runtime.core import hostlist, reach
from nodetools_runtime.config import DEFAULT_JOBS, ROLE_LABELS, ROLE_ORDER
from nodetools_runtime.core.diagnostics import debug
from nodetools_runtime.errors import NodetoolsError
from nodetools_runtime.core.inventory import Inventory
from nodetools_runtime.core.report import emit_timeout, render
from nodetools_runtime.core.runtime import Scanner
from nodetools_runtime.commands.context import Options, _apply_defaults, _interrupt_sensor_query, _inventory_path, _record, _role_hosts, _select, _write_json


def _cmd_inventory(args):
    if args.inventory_command == "platforms":
        from nodetools_runtime.support import show
        return show(args)
    if args.inventory_command == "import":
        from nodetools_runtime.core.inventory_import import import_hostslist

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
        elif args.bak_mode == "similar" and not args.key_value:
            lines = list(stream)
            if not bak.compare_fields(lines, autodetect=True, summary=True):
                bak.collect_text(lines, "similar")
        elif args.bak_mode is None or args.key_value:
            lines = list(stream)
            bak.collect_text(lines, "diff" if args.bak_mode in (None, "similar") else args.bak_mode)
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
