from inventory_fixtures import DEFAULTS
import csv
import io
import pytest
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from nodetools_runtime.caps import tray_monitor as mon
from nodetools_runtime.oem.vendors.smc.monitor import GPU_PATH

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
                if name.endswith(".redfish.json.gz"):
                    from nodetools_runtime.audit.redfish_snapshot import load
                    archive, = (ROOT / "docs/hardware").rglob(name)
                    data = {k: v["body"] for k, v in load(archive)["resources"].items()}
                else:
                    data = json.loads((ROOT / f"tests/fixtures/certified/{name}.json").read_text())
                if plan == "nvl":
                    data.update(json.loads((ROOT / "tests/fixtures/certified/smc_gb300_gpu_power.json").read_text()))
                get = Mock(side_effect=data.get)
                rows, error = mon.collect(SimpleNamespace(redfish=SimpleNamespace(get=get)), plan)
                self.assertIsNone(error)
                self.assertEqual([c.args[0] for c in get.call_args_list], record["direct_requests"])
                self.assertEqual(len(rows), 5)
                self.assertIsNotNone(rows[2]["value"])
                self.assertLessEqual(rows[3]["value"], rows[4]["value"])
                tested += 1
        self.assertEqual(tested, 8)

    def test_partial(self):
        data = {"Fans": [{"Name": "A", "Reading": 0, "ReadingUnits": "RPM"},
                         {"Name": "B", "Reading": 800, "ReadingUnits": "RPM"}]}
        get = Mock(side_effect=[data, None, None])
        rows, error = mon.collect(SimpleNamespace(redfish=SimpleNamespace(get=get)), "smc200")
        self.assertIsNone(error)
        self.assertEqual([r["value"] for r in rows], [None, None, None, 0, 800])

    def test_csv_rounding(self):
        import io
        from nodetools_runtime.core.report import TrayCSV
        stream = io.StringIO()
        values = [26.5, 1778.711656, None, 0, 33897]
        rows = [dict(kind=f[0], value=v) for f, v in zip(mon.FIELDS, values)]
        TrayCSV(stream).write(dict(timestamp="t", name="n", model="SMC GB300", readings=rows))
        self.assertEqual(stream.getvalue().splitlines()[1], "t,n,SMC GB300,27,1779,NA,0,33897")
        self.assertEqual(rows[0]["value"], 26.5)



def saved(name):
    return json.loads((ROOT / "tests/fixtures/certified" / (name + ".json")).read_text())

@pytest.mark.parametrize("plan", ["smc200", "smc300"])
@pytest.mark.parametrize("failure", ["missing", "null", "error", "wrong-unit", "wrong-id", "read-error"])
def test_optional_gpu_unavailable_is_na_without_sample_error(failure, plan):
    from nodetools_runtime.errors import NodetoolsError
    data = saved("hgx_b300_smc_01120203")
    if failure == "missing":
        data.pop(GPU_PATH)
    elif failure == "null":
        data[GPU_PATH]["Reading"] = None
    elif failure == "error":
        data[GPU_PATH] = {"error": {"code": "Unavailable"}}
    elif failure == "wrong-unit":
        data[GPU_PATH]["ReadingUnits"] = "A"
    elif failure == "wrong-id":
        data[GPU_PATH]["Id"] = "another-sensor"
    def get(path):
        if failure == "read-error" and path == GPU_PATH:
            raise NodetoolsError("optional GPU sensor unavailable")
        return data.get(path)
    rows, error = mon.collect(SimpleNamespace(redfish=SimpleNamespace(get=get)), plan)
    assert error is None and rows[2]["value"] is None
    assert all(rows[i]["value"] is not None for i in [0, 1, 3, 4])

@pytest.mark.parametrize("key", ["chassis_id", "temp_chassis_id"])
def test_verified_hgx_chassis_one_keeps_five_metric_route(key):
    config = {"system_model": "SYS-822GS-NB3RT", key: "1"}
    assert mon.layout(config) == "smc300"
    config[key] = "other"
    assert mon.layout(config) is None

@pytest.mark.parametrize("name,plan", [("hgx_b300_kaytus_203ef", "kaytus"), ("smc_gb300", "nvl")])
def test_other_trays_also_treat_missing_gpu_as_optional(name, plan):
    data = saved(name)
    if plan == "kaytus":
        rows = data[mon.BASE + "1/ThresholdSensors"]["Sensors"]
        rows[:] = [row for row in rows if row.get("Name") != "GPU_Total_Power"]
    else:
        data.pop(GPU_PATH, None)
    readings, error = mon.collect(SimpleNamespace(redfish=SimpleNamespace(get=data.get)), plan)
    assert error is None and readings[2]["value"] is None


@pytest.mark.parametrize("configured", [True, False])
@pytest.mark.parametrize("missing_gpu", [True, False])
def test_cli_resolved_monitor_schema_and_optional_gpu(tmp_path, monkeypatch, capsys, configured, missing_gpu):
    from nodetools_runtime import cli
    from nodetools_runtime.core import runtime, model
    data = saved("hgx_b300_smc_01120203")
    if missing_gpu:
        data.pop(GPU_PATH)
    get = Mock(side_effect=data.get)
    def build(host, *args, **kwargs):
        d = model.Device(host, redfish_factory=lambda _: SimpleNamespace(get=get, close=lambda: None),
                         ipmi_factory=lambda _: None)
        d.identity = {"manufacturer": "Supermicro", "model": "SYS-822GS-NB3RT"}
        d.profile = {"platform": "hgx", "odm": "smc", "generation": "b300"}
        return d
    monkeypatch.setattr(runtime, "build_device", build)
    inventory = tmp_path / "inventory.ini"
    text = DEFAULTS + "oem=smc\n[compute]\nnode host=192.0.2.1\n"
    if configured:
        text += "[compute:vars]\nplatform=hgx\noem=smc\ngpu=b300\ntemp_chassis_id=1\n"
    inventory.write_text(text)
    assert cli.main(["nodemon", "node", "-i", str(inventory), "--count", "1"]) == 0
    output = capsys.readouterr()
    assert not output.err
    row, = csv.DictReader(io.StringIO(output.out))
    assert (row["GPU_W"] == "NA") is missing_gpu
    assert row["FAN_MIN"] != "NA" and row["FAN_MAX"] != "NA"
    assert [call.args[0] for call in get.call_args_list] == [
        mon.BASE + "1/Thermal", mon.BASE + "1/Power", GPU_PATH]


@pytest.mark.parametrize("oem,product,expected", [
    ("smc", "SYS-822GS-NB3RT", GPU_PATH),
    ("wistron", "GB300", GPU_PATH),
    ("kaytus", "KR9288-X3-A0-F0-01", mon.BASE + "1/ThresholdSensors"),
])
def test_machine_export_prioritizes_known_monitor_resource(tmp_path, monkeypatch, oem, product, expected):
    from nodetools_runtime.commands import redfish_cli
    from nodetools_runtime.audit import redfish_snapshot
    inventory = tmp_path / "inventory.ini"
    inventory.write_text(DEFAULTS + "[compute]\nnode host=192.0.2.1 platform=hgx oem=" + oem +
                         " gpu=b300 temp_chassis_id=1\n")
    if oem == "wistron":
        inventory.write_text(DEFAULTS + "[compute]\nnode host=192.0.2.1 platform=nvl gpu=gb300 oem=wistron role=compute\n")
    args = SimpleNamespace(workers=2, seconds=10, max_requests=100,
                           output=str(tmp_path / "machine.json"), inventory=str(inventory),
                           host="node", timeout=None, debug=False, path=[])
    def capture(*args, **kwargs):
        assert expected in kwargs["extra_paths"]
        return {"schema": 1, "device": {}, "resources": {},
                "capture": dict(complete=True, seconds=0, pending=0,
                                transport_errors=0, stop_reason="completed")}
    monkeypatch.setattr(redfish_snapshot, "capture", capture)
    monkeypatch.setattr(redfish_cli.scan, "read_identity", lambda *args: {})
    assert redfish_cli.dump(args) == 0


@pytest.mark.parametrize("plan", ["smc200", "smc300", "kaytus", "nvl"])
@pytest.mark.parametrize("failure", ["missing", "read-error"])
def test_every_missing_monitor_value_is_na_without_extra_error(plan, failure):
    from nodetools_runtime.errors import NodetoolsError
    def get(path):
        if failure == "read-error":
            raise NodetoolsError("reading unavailable")
        return None
    readings, error = mon.collect(SimpleNamespace(redfish=SimpleNamespace(get=get)), plan)
    assert error is None and len(readings) == 5
    assert all(row["value"] is None and not row["available"] for row in readings)

@pytest.mark.parametrize("missing,unavailable", [
    ("Temperatures", {"inlet"}), ("PowerControl", {"node_power"}),
    ("Fans", {"fan_min", "fan_max"}),
])
def test_other_missing_columns_preserve_available_monitor_values(missing, unavailable):
    data = saved("hgx_b300_smc_01120203")
    path = mon.BASE + ("1/Power" if missing == "PowerControl" else "1/Thermal")
    data[path].pop(missing)
    readings, error = mon.collect(SimpleNamespace(redfish=SimpleNamespace(get=data.get)), "smc300")
    assert error is None
    assert {row["kind"] for row in readings if row["value"] is None} == unavailable

def test_absent_fans_preserve_real_zero_power_without_an_extra_line():
    data = saved("hgx_b300_smc_01120203")
    for fan in data[mon.BASE + "1/Thermal"]["Fans"]:
        fan["Status"] = {"State": "Absent"}
    for control in data[mon.BASE + "1/Power"]["PowerControl"]:
        if control["Name"] == "System Power Control":
            control["PowerConsumedWatts"] = 0
    data.pop(GPU_PATH)
    readings, error = mon.collect(SimpleNamespace(redfish=SimpleNamespace(get=data.get)), "smc300")
    assert error is None
    assert [row["value"] for row in readings][1:] == [0, None, None, None]


def test_cli_all_unavailable_fields_are_one_na_row(tmp_path, monkeypatch, capsys):
    from nodetools_runtime import cli
    from nodetools_runtime.core import runtime, model
    def build(host, *args, **kwargs):
        return model.Device(host, redfish_factory=lambda _: SimpleNamespace(
            get=lambda path: None, close=lambda: None), ipmi_factory=lambda _: None)
    monkeypatch.setattr(runtime, "build_device", build)
    inventory = tmp_path / "inventory.ini"
    inventory.write_text(DEFAULTS + "[compute]\nnode host=192.0.2.1\n[compute:vars]\n"
                         "platform=hgx\noem=smc\ngpu=b300\n")
    assert cli.main(["nodemon", "node", "-i", str(inventory)]) == 0
    output = capsys.readouterr()
    assert output.err == ""
    row, = csv.DictReader(io.StringIO(output.out))
    assert [row[key] for _, key, _ in mon.FIELDS] == ["NA"] * 5


@pytest.mark.parametrize("vendor,product", [
    ("dell", "PowerEdge XE9780"), ("smc", "SYS-822GS-NBRT"),
    ("smc", "SYS-822GS-NB3RT"), ("kaytus", "KR9288-X3-A0-F0-01"),
])
def test_monitor_respects_explicit_platform_vendor_and_role(vendor, product):
    config = dict(platform="hgx", oem=vendor, system_model=product)
    assert mon.layout(config)
    for override in (dict(oem="byd"), dict(platform="gb200"), dict(role="powershelf")):
        assert mon.layout({**config, **override}) is None
