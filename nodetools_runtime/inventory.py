"""Inventory parsing and generation.

The inventory is an Ansible-style INI file. Each host lives in a group section
and carries its BMC address plus optional per-host variables::

    [compute]
    vdc1-pro2-t10-gpu-cp-01 host=10.10.0.1
    vdc1-pro2-t10-gpu-cp-02 host=10.10.0.2

    [compute:vars]
    bmc_user=root
    bmc_password=0penBmc

    [nodehealth:defaults]
    jobs=18

A group can reference already defined hosts with a bare range such as HGX[531-602].

Variable precedence: ``[all:vars]`` < group ``:vars`` < per-host inline.
"""

import os
import re

from . import hostlist
from .config import (
    DEFAULT_REDFISH_CONNECT_TIMEOUT, DEFAULT_REDFISH_TIMEOUT, DEFAULTS_SECTION,
    NAME_ROLE_PATTERNS, ROLE_GROUPS,
)
from .errors import InventoryError

RESOURCE_ID_KEYS = ("system_id", "manager_id", "chassis_id", "temp_chassis_id")
_ADDRESS_KEYS = ("host", "bmc_ip", "ansible_host", "ip", "address")


def _strip_comment(line):
    if line.lstrip().startswith("#") or line.lstrip().startswith(";"):
        return ""
    out = []
    for ch in line:
        if ch == "#":
            break
        out.append(ch)
    return "".join(out).rstrip()


def _parse_kv(text):
    if "=" in text:
        key, _, value = text.partition("=")
        return key.strip(), value.strip()
    return None, None


def _as_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _credential_vars(values):
    """Normalize aliases within each precedence layer, before merging it."""
    result = dict(values)
    if "bmc_user" not in result and "bmc_username" in result:
        result["bmc_user"] = result["bmc_username"]
    return result


class Host:
    def __init__(self, name, address=None, variables=None, groups=None):
        self.name = name
        self.address = address
        self.vars = dict(variables or {})
        self.groups = list(groups or [])

    @property
    def role(self):
        declared = self.vars.get("role", "").strip().lower()
        if declared:
            if declared not in ROLE_GROUPS:
                raise InventoryError("unsupported role {!r} for {}".format(declared, self.name))
            return declared
        for group in self.groups:
            if group in ROLE_GROUPS:
                return ROLE_GROUPS[group]
        for pattern, role in NAME_ROLE_PATTERNS:
            if pattern in self.name:
                return role
        return "unknown"

    def get(self, key, default=None):
        return self.vars.get(key, default)


class Inventory:
    def __init__(self):
        self.hosts = {}       # name -> Host
        self.order = []       # insertion order of host names
        self.groups = {}      # group -> [names]
        self.all_vars = {}
        self.group_vars = {}  # group -> {k: v}
        self.defaults = {}

    # -- construction ----------------------------------------------------
    @classmethod
    def from_file(cls, path):
        if not os.path.exists(path):
            raise InventoryError("inventory not found: {}".format(path))
        with open(path, "r", encoding="utf-8") as handle:
            return cls.from_text(handle.read())

    @classmethod
    def from_text(cls, text):
        inv = cls()
        section = None
        section_vars = False
        host_lines = []  # (group, name, raw)
        for raw in text.splitlines():
            line = _strip_comment(raw)
            if not line.strip():
                continue
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                section = stripped[1:-1].strip()
                section_vars = section.endswith(":vars")
                if section_vars:
                    section = section[: -len(":vars")].strip()
                if section == DEFAULTS_SECTION:
                    section_vars = True
                if not section_vars:
                    inv.groups.setdefault(section, [])
                continue
            if section is None:
                raise InventoryError("host line outside a section: {!r}".format(raw))
            if section_vars:
                key, value = _parse_kv(stripped)
                if key is None:
                    continue
                if section == "" or section == "all":
                    inv.all_vars[key] = value
                elif section == DEFAULTS_SECTION:
                    inv.defaults[key] = value
                else:
                    inv.group_vars.setdefault(section, {})[key] = value
            else:
                host_lines.append((section, stripped))

        inline_vars = {}
        defined_names = {raw.split(maxsplit=1)[0] for _, raw in host_lines}
        for group, raw in host_lines:
            name, *settings = raw.split(maxsplit=1)
            if not any(mark in name for mark in "[]{},"):
                inv._add_host_line(group, raw, inline_vars)
                continue
            if settings:
                raise InventoryError(f"[{group}] range {name!r} must be a membership-only line")
            members = hostlist.expand(name)
            if not members or any(any(mark in member for mark in "[]{},") for member in members):
                raise InventoryError(f"[{group}] invalid host range {name!r}")
            for member in members:
                if member not in defined_names:
                    raise InventoryError(f"[{group}] range {name!r} references undefined host {member}")
                inv._add_host_line(group, member, inline_vars)
        for host in inv.hosts.values():
            host.vars.update(_credential_vars(inv.all_vars))
            for group in host.groups:
                host.vars.update(_credential_vars(inv.group_vars.get(group, {})))
            host.vars.update(_credential_vars(inline_vars[host.name]))
            for field in RESOURCE_ID_KEYS:
                value = host.get(field)
                if value and (value in (".", "..") or any(char in value for char in "/\\?#%")):
                    raise InventoryError("invalid {} for {}".format(field, host.name))
            # Validate explicit roles during parsing, before any BMC operation.
            if host.get("role"):
                _ = host.role
        return inv

    def _add_host_line(self, group, raw, inline_vars):
        tokens = raw.split()
        name = tokens[0]
        inline = {}
        address = None
        for token in tokens[1:]:
            key, value = _parse_kv(token)
            if key is None:
                if address is None:
                    address = token
                continue
            if key in _ADDRESS_KEYS:
                address = value
            else:
                inline[key] = value

        inline_vars.setdefault(name, {}).update(inline)

        if name in self.hosts:
            host = self.hosts[name]
            if group not in host.groups:
                host.groups.append(group)
            if address and not host.address:
                host.address = address
        else:
            host = Host(name, address=address, groups=[group])
            self.hosts[name] = host
            self.order.append(name)
        if name not in self.groups.setdefault(group, []):
            self.groups[group].append(name)

    # -- queries ---------------------------------------------------------
    def members(self, group):
        return list(self.groups.get(group, []))

    def get(self, name):
        return self.hosts.get(name)

    def default(self, key, fallback=None):
        return self.defaults.get(key, fallback)

    def default_bool(self, key, fallback=False):
        return _as_bool(self.defaults.get(key), fallback)


def hostslist_entries(path, strict=False):
    """Read legacy device labels, host names, and BMC addresses."""
    if not os.path.exists(path):
        raise InventoryError("hosts.list not found: {}".format(path))
    with open(path, "r", encoding="utf-8-sig") as handle:
        for number, raw in enumerate(handle, 1):
            line = _strip_comment(raw).strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 3:
                if strict:
                    raise InventoryError(f"{path}:{number}: expected device type, hostname, and BMC address")
                continue
            device_type, hostname, bmc_ip = parts[:3]
            label = device_type.casefold()
            if label in ("physicalnode", "smc", "avr", "dell") or label.startswith(("smc-", "avr-")):
                group = "compute"
            elif label == "powershelf":
                group = "powershelf"
            elif label in ("switch", "nvswitch", "nvlswitch"):
                group = "nvswitch"
            else:
                group = "switch"
            legacy_group = None
            if group == "compute" and label != "physicalnode":
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", device_type):
                    raise InventoryError(f"{path}:{number}: invalid device label")
                legacy_group = device_type.upper()
            yield group, legacy_group, hostname, bmc_ip


def generate_from_hostslist(path):
    """Build initial inventory text from a hosts.list."""
    buckets = {}
    aliases = {}
    for group, legacy_group, hostname, bmc_ip in hostslist_entries(path):
        buckets.setdefault(group, []).append((hostname, bmc_ip))
        if legacy_group:
            aliases.setdefault(legacy_group, {})[hostname] = None

    lines = [
        "# nodetools inventory (generated from hosts.list)",
        "# Edit credentials below to match your environment.",
        "",
    ]
    group_order = ("compute", "nvswitch", "powershelf", "switch")
    for group in group_order:
        entries = buckets.get(group) or []
        if not entries:
            continue
        lines.append("[{}]".format(group))
        for hostname, bmc_ip in entries:
            lines.append("{} host={}".format(hostname, bmc_ip))
        lines.append("")

    for group, names in aliases.items():
        lines.extend([f"[{group}]", hostlist.compact(names), ""])

    lines += [
        "[all:vars]",
        "bmc_user=root",
        "bmc_password=0penBmc",
        "",
        "[compute:vars]",
        "bmc_user=root",
        "bmc_password=0penBmc",
        "",
        "[nvswitch:vars]",
        "nvswitch_bmc_user=root",
        "nvswitch_bmc_password=p@ssw0rd@NVSW",
        "",
        "[powershelf:vars]",
        "powershelf_bmc_user=root",
        "powershelf_bmc_password=0penBmc",
        "",
        "[{}]".format(DEFAULTS_SECTION),
        "jobs=18",
        "timeout=10",
        "node_timeout=30",
        f"redfish_timeout={DEFAULT_REDFISH_TIMEOUT}",
        f"redfish_connect_timeout={DEFAULT_REDFISH_CONNECT_TIMEOUT:g}",
        "summary=false",
        "",
    ]
    return "\n".join(lines)
