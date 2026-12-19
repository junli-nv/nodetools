"""Create or merge inventories from legacy host and credential files."""

from collections import defaultdict
import fcntl
import os
from pathlib import Path
import re
import shlex
import stat
import tempfile

from nodetools_runtime.core import hostlist
from nodetools_runtime.errors import InventoryError
from nodetools_runtime.core.inventory import CREDENTIALS, Inventory, _strip_comment, validate_target

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_ADDRESS = re.compile(r"[A-Za-z0-9_.:%\[\]-]+")


def read_credentials(path):
    try:
        lines = Path(path).read_text().splitlines()
    except (OSError, UnicodeError) as exc:
        raise InventoryError("could not read credentials file {}".format(path)) from exc
    assignments = {}
    for number, raw in enumerate(lines, 1):
        try:
            tokens = shlex.split(raw, comments=True)
        except ValueError:
            raise InventoryError("invalid credential quoting at line {}".format(number)) from None
        if not tokens:
            continue
        if tokens[0] == "export":
            tokens = tokens[1:]
        if len(tokens) != 1 or "=" not in tokens[0]:
            raise InventoryError("expected a credential assignment at line {}".format(number))
        key, value = tokens[0].split("=", 1)
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            raise InventoryError("invalid credential name at line {}".format(number))
        rhs = raw.partition("=")[2].strip()
        reference = re.fullmatch(r"\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))", rhs)
        if reference:
            name = reference.group(1) or reference.group(2)
            if name not in assignments:
                raise InventoryError("unknown credential reference at line {}".format(number))
            value = assignments[name]
        if key not in CREDENTIALS or key in assignments:
            raise InventoryError(f"unexpected or duplicate credential at line {number}")
        if not value or value != value.strip() or "#" in value:
            raise InventoryError(f"invalid or unrepresentable credential at line {number}")
        assignments[key] = value
    missing = [k for k in CREDENTIALS if k not in assignments]
    if missing:
        raise InventoryError("missing credentials: " + ", ".join(missing))
    return assignments


def plan_import(text, source, *, oem, platform, credentials, gpu=""):
    validate_target(oem, platform)
    gpu = (gpu or "").strip().lower()
    if any(c in gpu for c in "\r\n#;"):
        raise InventoryError("gpu must be a single inventory value")
    inventory = Inventory.from_text(text)
    existing = defaultdict(list)
    for host in inventory.hosts.values():
        existing[host.name.casefold()].append(host)

    roles = {"physicalnode": "compute", "switch": "nvswitch", "nvswitch": "nvswitch",
             "nvlswitch": "nvswitch", "powershelf": "powershelf"}
    additions = defaultdict(list)
    settings = {}
    records = {}
    conflicts = []
    registered = 0
    for number, raw in enumerate(Path(source).read_text(encoding="utf-8-sig").splitlines(), 1):
        fields = _strip_comment(raw).split()
        if not fields:
            continue
        if len(fields) != 3:
            raise InventoryError(f"hosts.list line {number}: expected exactly three columns")
        label, name, address = fields
        if not _NAME.fullmatch(name) or not _ADDRESS.fullmatch(address):
            raise InventoryError(f"hosts.list line {number}: invalid hostname or BMC address")
        role = roles.get(label.lower())
        pod = None
        if not role:
            vendor, sep, suffix = label.lower().partition("-")
            vendor = {"avr": "aivres", "giga": "gigabyte"}.get(vendor, vendor)
            if vendor != oem or not _NAME.fullmatch(label) or (sep and not suffix):
                raise InventoryError(f"hosts.list line {number}: unknown label or OEM conflict")
            if sep:
                pod = label.upper()
            role = "compute"
        nvl = platform == "nvl"
        if role != "compute" and not nvl:
            raise InventoryError(f"hosts.list line {number}: {role} requires platform=nvl")
        group = f"{oem}_nvl_{role}" if nvl else f"{oem}_{platform}"
        base = group
        index = 1
        while group in inventory.groups or group in inventory.group_vars:
            current = inventory.group_vars.get(group, {}).get("gpu", inventory.all_vars.get("gpu", ""))
            if current.lower() == gpu:
                break
            index += 1
            group = f"{base}_{index}"
        key = name.casefold()
        record = (role, pod, address.casefold())
        if key in records:
            if records[key] != record:
                raise InventoryError(f"conflicting hosts.list entries for {name}")
            continue
        records[key] = record
        matches = existing[key]
        if len(matches) > 1:
            raise InventoryError(f"{name}: ambiguous existing hostname")
        if matches:
            host = matches[0]
            if (host.get("oem"), host.get("platform"), host.role) != (oem, platform, role):
                raise InventoryError(f"{name}: conflicting OEM, platform or role")
            if gpu and host.get("gpu", "") != gpu:
                raise InventoryError(f"{name}: conflicting GPU")
            if (host.address or "").casefold() != address.casefold():
                conflicts.append(f"{name}: BMC address differs")
                continue
            if any(host.get(k) != value for k, value in credentials.items()):
                conflicts.append(f"{name}: credentials differ")
            registered += 1
            name = host.name
        else:
            additions[group].append((name, address))
            settings[group] = dict(oem=oem, platform=platform, **credentials)
            if gpu:
                settings[group]["gpu"] = gpu
            if nvl:
                settings[group]["role"] = role
        if pod and (not matches or pod not in matches[0].groups):
            additions[pod].append((name, None))
    if not records:
        raise InventoryError("empty hosts.list")
    if not additions:
        return text, additions, registered, conflicts

    lines = text.splitlines(keepends=True)
    headers = []
    for index, raw in enumerate(lines):
        line = _strip_comment(raw).strip()
        if line.startswith("[") and line.endswith("]"):
            headers.append((index, line[1:-1].strip()))
    endings = {}
    for offset, (index, group) in enumerate(headers):
        end = headers[offset + 1][0] if offset + 1 < len(headers) else len(lines)
        while end > index + 1 and not lines[end - 1].strip():
            end -= 1
        endings[group] = end

    newline = "\r\n" if "\r\n" in text else "\n"
    inserts = []
    for group, hosts in additions.items():
        rows = "".join(
            f"{name} host={address}{newline}" for name, address in hosts if address is not None
        )
        members = [name for name, address in hosts if address is None]
        if members:
            rows += hostlist.compact(members) + newline
        if group in endings:
            at = endings[group]
            prefix = "" if lines[at - 1].endswith(("\n", "\r")) else newline
            inserts.append((at, False, prefix + rows))
        else:
            inserts.append((len(lines), True, newline + f"[{group}]{newline}" + rows))

    for at, _, block in reversed(sorted(inserts, key=lambda insertion: insertion[:2])):
        lines.insert(at, block)
    candidate = "".join(lines)
    for group, values in settings.items():
        if group not in inventory.groups and group not in inventory.group_vars:
            candidate += newline + f"[{group}:vars]" + newline
            candidate += "".join(f"{k}={v}{newline}" for k, v in values.items())
    parsed = Inventory.from_text(candidate)
    for group, hosts in additions.items():
        for name, address in hosts:
            node = parsed.get(name)
            before = inventory.get(name)
            if before and node.vars != before.vars:
                raise InventoryError(f"[{group}:vars] would change settings for {name}")
            if address and (node.address != address or node.role != records[name.casefold()][0]
                            or any(node.get(k) != v for k, v in settings[group].items())):
                raise InventoryError(f"{name}: conflicting settings in [{group}]")
    return candidate, additions, registered, conflicts


def import_hostslist(source, target, *, oem, platform, passwd_file, gpu="", apply=False):
    """Validate the full batch before replacing the private inventory."""
    credentials = read_credentials(passwd_file)

    def prepare(original):
        return plan_import(original.decode() if original is not None else "", source,
                           oem=oem, platform=platform, gpu=gpu, credentials=credentials)

    try:
        path = Path(target).resolve()
        if not apply:
            original = path.read_bytes() if path.exists() else None
            _, additions, registered, conflicts = prepare(original)
            return additions, registered, conflicts

        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(directory, fcntl.LOCK_EX)
            original, metadata = None, None
            if path.exists():
                with path.open("rb") as handle:
                    original = handle.read()
                    metadata = os.fstat(handle.fileno())
            text, additions, registered, conflicts = prepare(original)
            candidate = text.encode()
            if candidate != original or (metadata and stat.S_IMODE(metadata.st_mode) != 0o600):
                _replace_inventory(path, candidate, original, metadata)
        finally:
            os.close(directory)
        return additions, registered, conflicts
    except (OSError, UnicodeError) as exc:
        raise InventoryError(f"could not import into {target}: {exc}") from exc


def _replace_inventory(path, candidate, original, metadata):
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            if metadata is not None:
                current = os.fstat(handle.fileno())
                if (current.st_uid, current.st_gid) != (metadata.st_uid, metadata.st_gid):
                    os.fchown(handle.fileno(), metadata.st_uid, metadata.st_gid)
                os.fchmod(handle.fileno(), 0o600)
            handle.write(candidate)
            handle.flush()
            os.fsync(handle.fileno())
        if original is None:
            if path.exists():
                raise InventoryError("inventory appeared during import; retry")
        elif path.read_bytes() != original:
            raise InventoryError("inventory changed during import; retry")
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)
