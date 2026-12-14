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
