"""Inventory parsing and generation.

The inventory is an Ansible-style INI file. Each host lives in a group section
and carries its BMC address plus optional per-host variables::

    [compute]
    vdc1-pro2-t10-gpu-cp-01 host=10.10.0.1
    vdc1-pro2-t10-gpu-cp-02 host=10.10.0.2

    [compute:vars]
    bmc_username=root
    bmc_password=CHANGE_ME
    ipmi_bmc_username=root
    ipmi_bmc_password=CHANGE_ME
    oem=dell
    platform=hgx

    [nodehealth:defaults]
    jobs=18

A group can reference already defined hosts with a bare range such as HGX[531-602].

Variable precedence: ``[all:vars]`` < group ``:vars`` < per-host inline.
"""

import os
import re

from nodetools_runtime.core import hostlist
from nodetools_runtime.config import (
    DEFAULTS_SECTION, ROLE_GROUPS,
)
from nodetools_runtime.errors import InventoryError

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


PLATFORMS = ("generic", "hgx", "nvl")
CREDENTIALS = ("bmc_username", "bmc_password", "ipmi_bmc_username", "ipmi_bmc_password")


def check_key(key):
    replacements = {"bmc_user": "bmc_username", "generation": "gpu", "system_model": "gpu", "model": "gpu",
                    "product_vendor": "oem"}
    if key in replacements:
        raise InventoryError(f"removed inventory field {key}, use {replacements[key]}")


def validate_target(oem, platform):
    from nodetools_runtime.core.model import SIGNATURES
    from nodetools_runtime.oem.catalog import COMPONENT_SUPPLIERS
    if platform not in PLATFORMS:
        raise InventoryError("platform must be generic, hgx or nvl")
    if oem in COMPONENT_SUPPLIERS or not any(oem == name for name, _ in SIGNATURES):
        raise InventoryError("oem must name a supported system vendor")


def validate_host(host):
    if set(host.groups).intersection(("switch", "ibswitch", "spxswitch")) and not host.get("role"):
        if any(group in ROLE_GROUPS for group in host.groups):
            raise InventoryError(f"{host.name}: conflicting switch and BMC roles")
        return
    required = CREDENTIALS
    if host.role in ("nvswitch", "powershelf") and not any(
        host.get(key) for key in ("ipmi_bmc_username", "ipmi_bmc_password")
    ):
        required = ("bmc_username", "bmc_password")
    missing = [k for k in ("oem", "platform", *required) if not host.get(k)]
    if missing:
        raise InventoryError(f"{host.name}: missing " + ", ".join(missing))
    for k in ("oem", "platform"):
        host.vars[k] = host.vars[k].lower()
    if host.get("gpu"):
        host.vars["gpu"] = host.get("gpu").strip().lower()
    platform = host.get("platform")
    validate_target(host.get("oem"), platform)
    if platform in ("generic", "hgx"):
        host.vars.setdefault("role", "compute")
        if host.role != "compute":
            raise InventoryError(f"{host.name}: {platform} requires compute")
    elif not host.get("role"):
        raise InventoryError(f"{host.name}: NVL requires role=compute, nvswitch or powershelf")
    if any(g in ROLE_GROUPS and g != host.role for g in host.groups):
        raise InventoryError(f"{host.name}: role conflicts with group")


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
        return "switch" if {"switch", "ibswitch", "spxswitch"}.intersection(self.groups) else "unknown"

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
                raise InventoryError("host line outside a section")
            if section_vars:
                key, value = _parse_kv(stripped)
                if key is None:
                    continue
                check_key(key)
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
            host.vars.update(inv.all_vars)
            for group in host.groups:
                host.vars.update(inv.group_vars.get(group, {}))
            host.vars.update(inline_vars[host.name])
            for field in RESOURCE_ID_KEYS:
                value = host.get(field)
                if value and (value in (".", "..") or any(char in value for char in "/\\?#%")):
                    raise InventoryError("invalid {} for {}".format(field, host.name))
            validate_host(host)
        for name, host in inv.hosts.items():
            if host.role in ROLE_GROUPS and host.role not in host.groups:
                inv.groups.setdefault(host.role, []).append(name)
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
            check_key(key)
            if key in _ADDRESS_KEYS:
                address = value
            else:
                inline[key] = value

        inline_vars.setdefault(name, {}).update(inline)

        if name in self.hosts:
            host = self.hosts[name]
            if group not in host.groups:
                host.groups.append(group)
            if address and host.address and address != host.address:
                raise InventoryError(f"{name}: conflicting BMC addresses")
            if address and not host.address:
                host.address = address
        else:
            host = Host(name, address=address, groups=[group])
            self.hosts[name] = host
            self.order.append(name)
        if name not in self.groups.setdefault(group, []):
            self.groups[group].append(name)

    # -- queries ---------------------------------------------------------
    def select(self, selectors=(), groups=(), all_=False):
        """Resolve groups, names and ranges once, preserving first occurrence."""
        names = list(self.order) if all_ else []
        for group in groups:
            names.extend(self.members(group))
        for selector in selectors:
            for token in hostlist.split_top(selector):
                if token in self.groups:
                    names.extend(self.members(token))
                elif token in self.hosts:
                    names.append(token)
                elif token:
                    names.extend(hostlist.expand(token))
        return [self.get(name) or Host(name) for name in dict.fromkeys(names)]

    def members(self, group):
        return list(self.groups.get(group, []))

    def get(self, name):
        return self.hosts.get(name)

    def default(self, key, fallback=None):
        return self.defaults.get(key, fallback)

    def default_bool(self, key, fallback=False):
        return _as_bool(self.defaults.get(key), fallback)
