"""Import legacy credential assignments without executing a shell."""
import os
from pathlib import Path
import re
import shlex
import tempfile

from .errors import InventoryError
from .inventory import CREDENTIALS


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


def write_private(path, text):
    target = Path(path)
    fd, temporary = tempfile.mkstemp(prefix="."+target.name+".", dir=target.parent)
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
