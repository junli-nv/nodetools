"""Stream one compact CSV row per completed node sample."""

import csv

from .report import sensor_text


class TrayCSV:
    """Use one header for the entire batch, including failed or mixed nodes."""

    def __init__(self, stream, psu_mode=False):
        from .caps.tray_monitor import FIELDS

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
