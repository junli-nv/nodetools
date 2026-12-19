"""CLI options, selection and output helpers."""

import json
import math
import os
import signal
import sys
from nodetools_runtime.config import DEFAULT_INVENTORY, DEFAULT_JOBS, DEFAULT_NODE_TIMEOUT, DEFAULT_REDFISH_TIMEOUT, DEFAULT_SUMMARY, DEFAULT_TIMEOUT
from nodetools_runtime.core.diagnostics import debug
from nodetools_runtime.errors import NodetoolsError


_READ_WORDS = ("", "status", "check", "read")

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
        self.gpu_identity = getattr(args, "gpu_identity", False)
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

def _interrupt_sensor_query(signum, frame):
    # A read-only CLI query can exit without waiting for executor teardown.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        os.write(2, b"nodetools: interrupted\n")
    finally:
        os._exit(130)
