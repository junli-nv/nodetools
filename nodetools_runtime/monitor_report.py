"""Stream one compact CSV row per completed node sample."""

import csv
from decimal import Decimal, ROUND_HALF_UP


def _integer(value):
    if value is None:
        return "NA"
    return str(int(Decimal(str(value)).to_integral_value(rounding=ROUND_HALF_UP)))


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
                              *(_integer(values.get(k)) for k in self.kinds)])
        self.stream.flush()
