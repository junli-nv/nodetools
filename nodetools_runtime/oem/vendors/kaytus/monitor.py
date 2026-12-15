"""KR9288 threshold sensor layout."""
from nodetools_runtime.caps.tray_monitor import BASE

PATH = BASE + "1/ThresholdSensors"


def layout(variables):
    if str(variables.get("system_model") or "").strip().upper() == "KR9288-X3-A0-F0-01":
        if all(str(variables.get(k) or "1") == "1" for k in ("chassis_id", "temp_chassis_id")):
            return "kaytus"


def summary(fetch, value, index):
    path = PATH
    rows = index(fetch(path).get("Sensors"))
    inlet = value(rows.get("Inlet_Temp", {}), "deg_c")
    power = value(rows.get("Total_Power", {}), "watts")
    gpu = value(rows.get("GPU_Total_Power", {}), "watts")
    fans = [value(rows.get(f"FAN{i}_{side}_Speed", {}), "RPM")
            for i in range(20) for side in ("F", "R")]
    paths = [path] * 5
    return inlet, power, gpu, fans, paths
