import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from nodetools_runtime.caps import tray_monitor as mon

ROOT = Path(__file__).resolve().parents[1]


class TrayMonitor(unittest.TestCase):
    def test_archived_requests(self):
        records = json.loads((ROOT / "docs/certified-reads.json").read_text())["records"]
        tested = 0
        for record in records:
            config = record["configuration"]
            plan = mon.layout(config)
            if not plan or record["capability"] != "monitor":
                continue
            with self.subTest(device=record["id"]):
                name = "smc_gb300" if plan == "nvl" else record["fixture"]
                data = json.loads((ROOT / f"tests/fixtures/certified/{name}.json").read_text())
                if plan == "nvl":
                    data.update(json.loads((ROOT / "tests/fixtures/certified/smc_gb300_gpu_power.json").read_text()))
                get = Mock(side_effect=data.get)
                rows, error = mon.collect(SimpleNamespace(redfish=SimpleNamespace(get=get)), plan)
                self.assertIsNone(error)
                self.assertEqual([c.args[0] for c in get.call_args_list], record["direct_requests"])
                self.assertEqual(len(rows), 5)
                self.assertEqual(rows[2]["value"] is None, plan == "smc300")
                self.assertLessEqual(rows[3]["value"], rows[4]["value"])
                tested += 1
        self.assertEqual(tested, 6)

    def test_partial(self):
        data = {"Fans": [{"Name": "A", "Reading": 0, "ReadingUnits": "RPM"},
                         {"Name": "B", "Reading": 800, "ReadingUnits": "RPM"}]}
        get = Mock(side_effect=[data, None])
        rows, error = mon.collect(SimpleNamespace(redfish=SimpleNamespace(get=get)), "smc200")
        self.assertTrue(error)
        self.assertEqual([r["value"] for r in rows], [None, None, None, 0, 800])

    def test_csv_rounding(self):
        import io
        from nodetools_runtime.monitor_report import TrayCSV
        stream = io.StringIO()
        values = [26.5, 1778.711656, None, 0, 33897]
        rows = [dict(kind=f[0], value=v) for f, v in zip(mon.FIELDS, values)]
        TrayCSV(stream).write(dict(timestamp="t", name="n", model="SMC GB300", readings=rows))
        self.assertEqual(stream.getvalue().splitlines()[1], "t,n,SMC GB300,27,1779,NA,0,33897")
        self.assertEqual(rows[0]["value"], 26.5)
