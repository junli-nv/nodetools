"""Output formatting aligned with the legacy node* scripts.

Sensor lines are ``<node>: <field>,<field>,...`` so ``grep -v ,OK`` still works:

* ``nodefan``/``nodesensors`` fans: ``Id,Name,Speed,Health``
* ``nodepsu``:                        ``Id,Health,Reading``
* ``nodetemp``:                       ``Id,Name,Health,Reading``

``--summary`` collapses to one ``total/OK/nonOK`` line per node.
"""

import csv
import io
import math
import re
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

from nodetools_runtime.errors import is_timeout


def emit_timeout(name, error):
    """Emit a missing read on stdout and keep its timeout diagnostic on stderr."""
    if not is_timeout(error):
        return False
    print(f"{name}: NA", flush=True)
    print(f"{name}: {error}", file=sys.stderr, flush=True)
    return True

_OK = ("ok", "on", "enabled", "true")

# Per-capability field order; matches the legacy scripts' field layout.
_FIELDS = {
    "fan": ("id", "name", "value", "health"),
    "psu": ("id", "health", "value"),
    "temp": ("id", "name", "health", "value"),
    "inlet": ("id", "health", "value"),
}
_DEFAULT_FIELDS = ("id", "name", "value", "health")


_DETAIL_UNITS = {"input_volts": "V", "input_amps": "A", "input_watts": "W", "output_watts": "W"}
_ONE_DECIMAL = {"v", "volt", "volts", "a", "amp", "amps", "ampere", "amperes"}
_POWER_PART = re.compile(r"(in|out)=([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)([WVA])")


def sensor_text(value, unit=None):
    """Round only for display. Keep raw numbers for JSON and decisions."""
    if value in (None, "", "NA", "N/A") or isinstance(value, bool):
        return "NA"
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return str(value)
    if not number.is_finite():
        return "NA"
    step = Decimal("0.1") if str(unit).lower() in _ONE_DECIMAL else Decimal("1")
    with localcontext() as context:
        context.prec = max(context.prec, number.adjusted() + 3)
        rounded = number.quantize(step, rounding=ROUND_HALF_UP)
    return str(rounded if rounded else rounded.copy_abs())


def _sensor_value(reading):
    value = reading.get("value")
    if isinstance(value, str) and value.startswith(("in=", "out=")):
        parts = []
        for part in value.split("/"):
            match = _POWER_PART.fullmatch(part)
            if not match:
                return value
            label, number, unit = match.groups()
            parts.append(f"{label}={sensor_text(number, unit)}{unit}")
        return "/".join(parts)
    return sensor_text(value, reading.get("unit"))


def _clean(value):
    return str(value).replace(" ", "_").replace(",", "_")


def _is_ok(health):
    return str(health).strip().lower() in _OK


def _fields(cap):
    return _FIELDS.get(str(cap).lower(), _DEFAULT_FIELDS)


def _csv_fields(reading, fields):
    row = [sensor_text(reading.get(field), _DETAIL_UNITS[field]) if field in _DETAIL_UNITS else reading.get(field)
           for field in fields]
    cells = [
        str(value).replace("\r", " ").replace("\n", " ") if value not in (None, "") else "NA"
        for value in row
    ]
    stream = io.StringIO()
    csv.writer(stream).writerow(cells)
    return stream.getvalue().rstrip("\r\n")


def _partial_psu_rows(result):
    """Only fill known bays. Keep ambiguous IDs as explicit layout errors."""
    count = result["psu_slot_count"]
    slots = [str(i) for i in range(count)]
    by_id = {}
    for row in result["readings"]:
        ident = row.get("id")
        if ident not in slots or ident in by_id:
            return None
        by_id[ident] = row
    return [by_id.get(slot, {"id": slot, "name": "Power Supply " + slot,
                             "health": "NA", "value": "NA"}) for slot in slots]


def _partial_sensor_rows(result):
    """Match shelf readings by OEM sensor ID, never by array position."""
    units = result.get("fan_units") or result["shelf_units"]
    rows = {}
    for row in result["readings"]:
        ident = row.get("id")
        if ident not in units or ident in rows:
            return None
        if result["cap"] == "fan" and row.get("unit") != units[ident]:
            return None
        value = row.get("value")
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
            row = dict(row, value="NA")
        rows[ident] = row
    return [rows.get(ident, dict(id=ident, name="NA", unit=unit, health="NA", value="NA"))
            for ident, unit in units.items()]


def format_readings(result, details=False, errors_only=False):
    lines = []
    if result.get("psu_slot_count") or result.get("shelf_units"):
        rows = (_partial_sensor_rows(result) if result.get("shelf_units")
                else _partial_psu_rows(result))
        if rows is not None:
            result = dict(result, readings=rows, error=None)
    if result.get("error"):
        lines.append("{}: ERROR {}".format(result["name"], result["error"]))
        return lines
    fields = _fields(result["cap"])
    for reading in result["readings"]:
        if result.get("psu_slot_count"):
            if errors_only and reading.get("health") == "OK" and reading.get("input_watts") is not None:
                continue
            if reading.get("value") in (None, ""):
                reading = dict(reading, value="NA")
        if (errors_only and result.get("shelf_units") and reading.get("health") == "OK"
                and reading.get("value") != "NA"):
            continue
        if result["cap"] in _FIELDS:
            value = _fan_speed(reading) if result["cap"] == "fan" and not details else _sensor_value(reading)
            reading = dict(reading, value=value)
        if details and result["cap"] == "fan":
            cells = _csv_fields({**reading, "unit": _fan_unit(reading)},
                                ("id", "name", "value", "unit", "health"))
        elif details and result["cap"] == "psu" and reading["id"] == "HSC-DC-IN":
            cells = _csv_fields(reading, ("id", "input_volts", "input_amps", "input_watts"))
        elif details and result["cap"] == "psu":
            cells = _csv_fields(reading, (
                "name", "manufacturer", "model", "firmware", "health", "input_watts", "output_watts",
            ))
        elif result["cap"] == "temp":
            cells = _csv_fields(reading, fields)
        else:
            cells = ",".join(_clean(reading.get(field, "")) for field in fields)
        lines.append("{}: {}".format(result["name"], cells))
    return lines


def format_inlet_temperature(result):
    for reading in result["readings"]:
        temperature = sensor_text(reading.get("value"))
        if temperature != "NA":
            return "{}: {}".format(result["name"], temperature)
    return "{}: NA".format(result["name"])


def _fan_unit(reading):
    unit = str(reading.get("unit") or "").lower()
    if unit in ("percent", "percentage", "%"):
        return "%"
    if unit in ("rpm", "r/min", "rev/min"):
        return "RPM"
    return reading.get("unit") or "NA"


def _fan_speed(reading):
    value = _sensor_value(reading)
    if value == "NA":
        return "NA"
    if _fan_unit(reading) == "%":
        return "{}%".format(value)
    return value


def fan_display_rows(result):
    unit = result.get("fan_display_unit", "RPM")
    return [row for row in result["readings"] if _fan_unit(row) == unit]


def format_fan_speeds(result):
    if result.get("error"):
        return format_readings(result)
    speeds = ",".join(_fan_speed(row) for row in fan_display_rows(result)) or "NA"
    return ["{}: {}".format(result["name"], speeds)]


def format_summary(result):
    name = result["name"]
    if result.get("error"):
        return ["{}: ERROR {}".format(name, result["error"])]
    readings = result["readings"]
    ok = sum(1 for r in readings if _is_ok(r["health"]))
    bad = len(readings) - ok
    return [
        "{}: {},{},total={},OK={},nonOK={}".format(
            name, result["cap"].upper(), result["role"], len(readings), ok, bad
        )
    ]


def format_lines(result):
    """Info subjects (power/eventlog/inventory/...): verbatim ``node: ...`` lines.

    The handler already produced the full ``<node>: <payload>`` (or
    ``<node>[HMC]: ...``) line, so this only appends the error line when one
    occurred.
    """
    if result.get("error"):
        return ["{}: ERROR {}".format(result["name"], result["error"])]
    return list(result.get("lines") or [])


def render(results, summary=False, errors_only=False, details=False, fan_speeds=False):
    lines = []
    for result in results:
        if result.get("fan_units") and not summary:
            rows = _partial_sensor_rows(result)
            if rows is not None:
                result = dict(result, error=None, readings=[
                    dict(row, health=row.get("state") or "NA")
                    if row.get("value") == "NA" and _is_ok(row.get("health"))
                    else row for row in rows
                ])
        if "lines" in result:
            block = format_lines(result)
        elif result.get("notice"):
            block = [] if errors_only else ["{}: {}".format(result["name"], result["notice"])]
        elif summary:
            block = format_summary(result)
        elif fan_speeds:
            block = format_fan_speeds(result)
        else:
            block = format_readings(result, details=details, errors_only=errors_only)
            if errors_only and (result.get("psu_slot_count") or result.get("shelf_units")):
                lines.extend(block)
                continue
        if errors_only:
            block = [line for line in block if "ERROR" in line or ",OK" not in line]
        lines.extend(block)
    return lines


class TrayCSV:
    """Use one header for the entire batch, including failed or mixed nodes."""

    def __init__(self, stream, psu_mode=False):
        from nodetools_runtime.caps.tray_monitor import FIELDS

        self.stream = stream
        self.writer = csv.writer(stream, lineterminator="\n")
        fields = list(FIELDS)
        if psu_mode:
            fields.extend((key.lower(), key, "") for key in ("PSU_MODE", "PSU_HEALTH", "PSU_STATE"))
        self.kinds = [kind for kind, _, _ in fields]
        self.writer.writerow(["TIMESTAMP", "NODE", "MODEL", *(key for _, key, _ in fields)])

    def write(self, result):
        values = {item["kind"]: item.get("value") for item in result["readings"]}
        self.writer.writerow([result["timestamp"], result["name"], result.get("model") or "NA",
                              *(sensor_text(values.get(k)) for k in self.kinds)])
        self.stream.flush()
