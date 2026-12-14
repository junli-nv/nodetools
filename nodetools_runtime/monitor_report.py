"""Stream one compact CSV row per completed node sample."""

import csv

from .report import sensor_text


class TrayCSV:
    """Use one header for the entire batch, including failed or mixed nodes."""

    def __init__(self, stream):
        from .caps.tray_monitor import FIELDS

        self.stream = stream
        self.writer = csv.writer(stream, lineterminator="\n")
        self.kinds = [kind for kind, _, _ in FIELDS]
        self.writer.writerow(["TIMESTAMP", "NODE", "MODEL", *(key for _, key, _ in FIELDS)])

    def write(self, result):
        values = {item["kind"]: item.get("value") for item in result["readings"]}
        self.writer.writerow([result["timestamp"], result["name"], result.get("model") or "NA",
                              *(sensor_text(values.get(k)) for k in self.kinds)])
        self.stream.flush()
