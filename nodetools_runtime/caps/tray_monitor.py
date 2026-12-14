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
MODELS = {"KR9288-X3-A0-F0-01": "kaytus", "SYS-822GS-NB3RT": "smc300",
          "SYS-822GS-NBRT": "smc200"}


def layout(variables):
    model = str(variables.get("system_model") or "").strip().upper()
    if model in MODELS:
        if any(variables.get(key) and str(variables[key]) != "1"
               for key in ("chassis_id", "temp_chassis_id")):
            return None
        return MODELS[model]
    if (variables.get("platform") == "nvl" and variables.get("generation") == "gb300"
            and variables.get("oem") == "smc"):
        if any(variables.get(key) and str(variables[key]) != "Chassis_0"
               for key in ("chassis_id", "temp_chassis_id")):
            return None
        return "nvl"
    return None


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
    errors = []

    def fetch(path, optional=False):
        try:
            data = device.redfish.get(path)
        except AuthError:
            raise
        except NodetoolsError as exc:
            if not optional:
                errors.append(str(exc))
            return {}
        ident = data.get("@odata.id", path) if isinstance(data, dict) else None
        if (not isinstance(data, dict) or "error" in data or not isinstance(ident, str)
                or ident.split("?")[0] != path.split("?")[0]):
            if not optional:
                errors.append("unavailable " + path)
            return {}
        return data

    if plan == "kaytus":
        path = BASE + "1/ThresholdSensors"
        rows = index(fetch(path).get("Sensors"))
        inlet = value(rows.get("Inlet_Temp", {}), "deg_c")
        power = value(rows.get("Total_Power", {}), "watts")
        gpu = value(rows.get("GPU_Total_Power", {}), "watts")
        fans = [value(rows.get(f"FAN{i}_{side}_Speed", {}), "RPM")
                for i in range(20) for side in ("F", "R")]
        paths = [path] * 5
    elif plan == "nvl":
        path = BASE + "Chassis_0/Sensors?$expand=."
        rows = index(fetch(path).get("Members"), "Id")
        inlet = value(rows.get("Chassis_0_Front_IO_Temp_0", {}), "Cel", "Temperature")
        power = value(rows.get("Chassis_0_TotalHSC_Power_0", {}), "W", "Power")
        total = fetch(GPU_PATH, optional=True)
        gpu = value(total, "W", "Power") if total.get("Id") == GPU else None
        fans = [value(rows.get(f"Chassis_0_FAN_{i}_{side}", {}), "RPM", "Rotational")
                for i in range(1, 9) for side in ("FRONT", "REAR")]
        paths = [path, path, GPU_PATH, path, path]
    else:
        path = BASE + "1/Thermal"
        thermal = fetch(path)
        temps = index(thermal.get("Temperatures"))
        inlet = value(temps.get("Inlet Temp", {}), field="ReadingCelsius")
        power_path = BASE + "1/Power"
        controls = index(fetch(power_path).get("PowerControl"))
        power = value(controls.get("System Power Control", {}), field="PowerConsumedWatts")
        gpu = None
        if plan == "smc300":
            total = fetch(GPU_PATH, optional=True)
            gpu = value(total, "W", "Power") if total.get("Id") == GPU else None
        fans = [value(row, "RPM") for row in index(thermal.get("Fans")).values()]
        paths = [path, power_path, GPU_PATH if plan == "smc300" else None, path, path]

    speeds = [v for v in fans if v is not None]
    expected = {"kaytus": 40, "smc200": 5, "smc300": 6, "nvl": 16}[plan]
    if len(speeds) != expected:
        errors.append(f"valid RPM readings {len(speeds)}/{expected}")
    readings = []
    values = inlet, power, gpu, min(speeds, default=None), max(speeds, default=None)
    for (kind, key, unit), reading, source in zip(FIELDS, values, paths):
        if reading is None and source and kind not in ("gpu_power", "fan_min", "fan_max"):
            errors.append(key + " unavailable")
        readings.append(dict(kind=kind, id=key, name=key, value=reading, unit=unit,
                             source=source, estimated=False, available=reading is not None))
    return readings, "; ".join(errors) or None
