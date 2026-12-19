import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from nodetools_runtime.audit.redfish_snapshot import Replay, load
from nodetools_runtime.subjects import management


class SmcReads(unittest.TestCase):
    def test_explicit_shelf_chassis(self):
        for model in ("PF-1333-7RB", "PF-1333-9RB"):
            with self.subTest(model=model):
                get = Mock(return_value={"Model": model, "SerialNumber": "example"})
                device = SimpleNamespace(role="powershelf", vars={"chassis_id": "powershelf"},
                                         odm=SimpleNamespace(read_management_fixed=False),
                                         redfish=SimpleNamespace(get=get))
                self.assertEqual(list(management.fru(device)), [f"Chassis {model} serial=example"])
                get.assert_called_once_with("/redfish/v1/Chassis/powershelf")

    def test_compute_supplement(self):
        root = Path(__file__).resolve().parents[1]
        extra = json.loads((root / "tests/fixtures/certified/smc_gb300_read_supplement.json").read_text())
        archive = next((root / "docs/hardware/smc/nvl").rglob(extra["base"]))
        snapshot = load(str(archive))
        snapshot["resources"].update(extra["resources"])
        rf = Replay(snapshot)
        base = "/redfish/v1/Systems/HGX_Baseboard_0"
        self.assertTrue(rf.get(base)["Processors"])
        cards = rf.get(base + "/Processors?$expand=.")["Members"]
        self.assertEqual(sum(x.get("ProcessorType") == "GPU" for x in cards), 4)
        self.assertEqual(len(rf.get("/redfish/v1/Managers/BMC_0/VirtualMedia?$expand=.")["Members"]), 3)
        self.assertIn("Attributes", rf.get("/redfish/v1/Systems/System_0/Bios/Settings"))
