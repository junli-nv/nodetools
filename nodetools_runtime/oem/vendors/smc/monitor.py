"""Supermicro HGX and NVL summaries."""
from nodetools_runtime.caps.tray_monitor import BASE

GPU = "HGX_Chassis_0_TotalGPU_Power_0"
GPU_PATH = BASE + "HGX_Chassis_0/Sensors/" + GPU


def layout(variables):
    if variables.get("oem", "smc").lower() != "smc":
        return None
    platform = variables.get("platform", "hgx")
    if platform == "hgx":
        model = str(variables.get("system_model") or "").strip().upper()
        plan = {"SYS-822GS-NB3RT": "smc300", "SYS-822GS-NBRT": "smc200"}.get(model)
    elif platform == "gb300" or (platform == "nvl" and variables.get("gpu", variables.get("generation")) == "gb300"):
        if not variables.get("oem"):
            return None
        plan = "nvl"
    else:
        return None
    chassis = "Chassis_0" if plan == "nvl" else "1"
    if all(str(variables.get(k) or chassis) == chassis for k in ("chassis_id", "temp_chassis_id")):
        return plan


def nvl(fetch, value, index):
    path = BASE + "Chassis_0/Sensors?$expand=."
    rows = index(fetch(path).get("Members"), "Id")
    inlet = value(rows.get("Chassis_0_Front_IO_Temp_0", {}), "Cel", "Temperature")
    power = value(rows.get("Chassis_0_TotalHSC_Power_0", {}), "W", "Power")
    total = fetch(GPU_PATH)
    gpu = value(total, "W", "Power") if total.get("Id") == GPU else None
    fans = [value(rows.get(f"Chassis_0_FAN_{i}_{side}", {}), "RPM", "Rotational")
            for i in range(1, 9) for side in ("FRONT", "REAR")]
    paths = [path, path, GPU_PATH, path, path]
    return inlet, power, gpu, fans, paths


def hgx(fetch, value, index, *, gpu_sensor):
    path = BASE + "1/Thermal"
    thermal = fetch(path)
    temps = index(thermal.get("Temperatures"))
    inlet = value(temps.get("Inlet Temp", {}), field="ReadingCelsius")
    power_path = BASE + "1/Power"
    controls = index(fetch(power_path).get("PowerControl"))
    power = value(controls.get("System Power Control", {}), field="PowerConsumedWatts")
    gpu = None
    if gpu_sensor:
        total = fetch(GPU_PATH)
        gpu = value(total, "W", "Power") if total.get("Id") == GPU else None
    fans = [value(row, "RPM") for row in index(thermal.get("Fans")).values()]
    paths = [path, power_path, GPU_PATH if gpu_sensor else None, path, path]
    return inlet, power, gpu, fans, paths
