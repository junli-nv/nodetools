"""Fixed request plans for the five nodemon metrics. No discovery or retries."""
from .monitor import _number
from ..errors import AuthError, NodetoolsError

BASE = "/redfish/v1/Chassis/"
GPU = "HGX_Chassis_0_TotalGPU_Power_0"
GPU_PATH = BASE + "HGX_Chassis_0/Sensors/" + GPU
FIELDS = (
    ("inlet", "INLET_C", "°C"), ("node_power", "POWER_W", "W"),
    ("gpu_power", "GPU_W", "W"), ("fan_min", "FAN_MIN", "RPM"),
    ("fan_max", "FAN_MAX", "RPM"),
)


def layout(variables):
    from .. import oem
    return oem.monitor_plan(variables)


def index(items, key="Name"):
    result = {}
    for item in items if isinstance(items, list) else ():
        if isinstance(item, dict) and isinstance(item.get(key), str):
            name = item[key]
            result[name] = item if name not in result else {}
    return result


def value(row, unit=None, kind=None, field="Reading"):
    if unit and str(row.get("ReadingUnits")).lower() != unit.lower():
        return None
    if kind and row.get("ReadingType") != kind:
        return None
    if (row.get("Status") or {}).get("State") in ("Absent", "UnavailableOffline"):
        return None
    n = _number(row.get(field))
    if n is not None and n < 0 and (unit in ("W", "watts", "RPM") or field == "PowerConsumedWatts"):
        return None
    return n


def collect(device, plan):
    def fetch(path):
        try:
            data = device.redfish.get(path)
        except AuthError:
            raise
        except NodetoolsError:
            return {}
        ident = data.get("@odata.id", path) if isinstance(data, dict) else None
        if (not isinstance(data, dict) or "error" in data or not isinstance(ident, str)
                or ident.split("?")[0] != path.split("?")[0]):
            return {}
        return data

    from .. import oem
    reader = plan if callable(plan) else oem.MONITOR_READERS[plan]
    inlet, power, gpu, fans, paths = reader(fetch, value, index)

    speeds = [v for v in fans if v is not None]
    readings = []
    values = inlet, power, gpu, min(speeds, default=None), max(speeds, default=None)
    for (kind, key, unit), reading, source in zip(FIELDS, values, paths):
        readings.append(dict(kind=kind, id=key, name=key, value=reading, unit=unit,
                             source=source, estimated=False, available=reading is not None))
    if getattr(getattr(device, "options", None), "psu_mode", False):
        from .. import oem
        reader = getattr(oem.for_device(device), "psu_policy", None)
        if reader:
            try:
                readings.extend(reader(device))
            except AuthError:
                raise
            except NodetoolsError as exc:
                return readings, str(exc)
    if getattr(getattr(device, "options", None), "gpu_details", False):
        from .. import oem
        reader = getattr(oem.for_device(device), "gpu_details", None)
        if not reader or not callable(plan):
            raise NodetoolsError("GPU details unavailable for this layout")
        details = reader(fetch, value)
        readings.extend(details)
        missing = sum(not r["available"] for r in details)
        if missing:
            return readings, f"{missing} GPU readings unavailable"
    return readings, None


def collect_summary(device):
    """Summarize native monitor and fan readings without querying PSU slots."""
    from . import fan, monitor

    def read(reader):
        try:
            return reader(device)
        except AuthError:
            raise
        except NodetoolsError:
            return []

    readings = []
    for reader in (monitor._inlet, monitor._power):
        rows = read(reader)
        readings.extend(rows[:1])
    gpu_path = getattr(device.odm, "monitor_gpu_path", None)
    if gpu_path and device.vars.get("chassis_id") in (None, device.odm.monitor_chassis):
        sensor = read(lambda d: d.redfish.get(gpu_path)) or {}
        if (isinstance(sensor, dict) and sensor.get("Id") == gpu_path.rsplit("/", 1)[1]
                and sensor.get("@odata.id", gpu_path) == gpu_path):
            readings.append(dict(kind="gpu_power", value=value(sensor, "W", "Power"),
                                 unit="W", source=gpu_path))
    speeds = [_number(row.get("value")) for row in read(fan.collect) if row.get("unit") == "RPM"]
    speeds = [rpm for rpm in speeds if rpm is not None and rpm >= 0]
    if speeds:
        readings.extend([dict(kind="fan_min", value=min(speeds), unit="RPM"),
                         dict(kind="fan_max", value=max(speeds), unit="RPM")])
    return readings
