"""Offline checks for the December 16 SMC GB300 field samples."""
import gzip
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from nodetools_runtime.oem.vendors.nvidia.nvl import nvos
from nodetools_runtime.audit.redfish_snapshot import Replay

ROOT = Path(__file__).parent / "fixtures" / "smc_gb300_20261216"


def replay(name, count):
    with gzip.open(ROOT / (name + ".json.gz"), "rt") as stream:
        data = json.load(stream)
    assert len(data["resources"]) == count
    assert all(r["status"] == 200 for r in data["resources"].values())
    return Replay(data)


def test_gpu_and_switch_sensors():
    for name, count, prefix, chips in [
        ("compute", 194, "HGX_GPU", 4),
        ("switch", 61, "MGX_NVSwitch", 2),
    ]:
        rf = replay(name, count)
        for i in range(chips):
            path = f"/redfish/v1/Chassis/{prefix}_{i}/Sensors?$expand=."
            members = rf.get(path)["Members"]
            assert any(sensor.get("Reading") is not None for sensor in members)
            if name == "compute":
                assert len(members) == 7


def test_shelf_legacy_and_modern_counts():
    base = "/redfish/v1/Chassis/powershelf"
    for name, count in [("7rb", 6), ("9rb", 6), ("partial", 5), ("empty", 0)]:
        rf = replay(name, 6)
        model = "PF-1333-7RB" if name == "7rb" else "PF-1333-9RB"
        assert rf.get(base)["Model"] == model
        assert len(rf.get(base + "/Power")["PowerSupplies"]) == count
        modern = rf.get(base + "/PowerSubsystem/PowerSupplies?$expand=.")
        assert len(modern["Members"]) == count
        thermal = rf.get(base + "/Thermal")
        assert len(thermal["Fans"]) == count
        assert len(thermal["Temperatures"]) == 3 + 3 * count


def test_nvos_hwmon():
    samples = json.loads((ROOT / "nvos.json").read_text())
    assert len(samples) == 2
    for item in samples:
        assert len(item["temperature"]) == 7
        result = SimpleNamespace(returncode=0, stdout=item["hwmon"])
        with patch.object(nvos, "_ssh", return_value=result):
            row, = nvos._hsc(None, None, None)
        assert row["input_watts"] == round(int(result.stdout.split()[2]) / 1e6, 2)
        assert row["output_watts"] is None
