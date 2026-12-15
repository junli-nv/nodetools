import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime import cli, runtime, redfish_snapshot, scan
from nodetools_runtime.arguments import parse_args
from nodetools_runtime.errors import TransportError
from nodetools_runtime.inventory import Host
from nodetools_runtime.oem.vendors.dell import xe9780 as dell

DOC = Path(__file__).resolve().parents[1] / "docs"
DIR = DOC / "hardware/dell/hgx/poweredge-xe9780/redfish-archives"
CASES = [r for r in json.loads((DOC / "certified-reads.json").read_text())["records"]
         if r["id"].startswith("xe9780_")]


def replay(record, monkeypatch):
    data = redfish_snapshot.load(DIR / record["fixture"])
    host = Host("snapshot", "192.0.2.1", record["configuration"].copy(), ["compute"])
    transport = redfish_snapshot.Replay(data)
    monkeypatch.setattr(runtime, "Redfish", lambda *a, **k: transport)
    monkeypatch.setattr(runtime, "Ipmi", lambda *a, **k: None)
    monkeypatch.setattr(scan, "load", lambda *a: pytest.fail("unexpected discovery"))
    opts = cli.Options(parse_args([record["command"], "snapshot"]))
    opts.action = None
    runner = runtime.InfoRunner if record["capability"] == "macs" else runtime.Runner
    return runner(record["capability"], opts), host, transport


@pytest.mark.parametrize("record", CASES, ids=lambda r: r["id"])
def test_direct(record, monkeypatch):
    runner, host, t = replay(record, monkeypatch)
    result = runner._one(host)
    assert not result["error"]
    rows = result.get("readings", result.get("lines"))
    assert len(rows) == record["expected_rows"]
    assert t.requests == [(p, 200) for p in record["direct_requests"]]
    if runner.__class__ is runtime.InfoRunner:
        assert len(set(rows)) == 4
    elif runner.capability == "psu":
        assert len({r["id"] for r in rows}) == 12
        assert all(r["input_watts"] >= 0 and r["output_watts"] >= 0 for r in rows)
    elif runner.capability == "fan":
        assert len(rows) == 20 and all(r["unit"] == "RPM" and r["value"] >= 0 for r in rows)


def test_gpu_readings(monkeypatch):
    runner, host, t = replay(next(r for r in CASES if r["capability"] == "monitor"), monkeypatch)
    runner.options.gpu_details = True
    result = runner._one(host)
    assert not result["error"]
    assert len(t.requests) == 28
    for kind in ("gpu_temperature", "hbm_temperature", "gpu_device_power"):
        rows = [r for r in result["readings"] if r["kind"] == kind]
        assert [r["gpu"] for r in rows] == list(range(8))
        assert all(r["available"] for r in rows)
    t.records[dell.GPU]["body"]["Reading"] = 0
    t.records[dell.POWER]["body"]["ReadingUnits"] = "kW"
    t.records[dell.FANS]["body"]["Members"].pop()
    runner.options.gpu_details = False
    assert [r["value"] for r in runner._one(host)["readings"]][1:] == [None, 0, None, None]
    host.vars["chassis_id"] = "other"
    assert not dell.matches(host.vars)


def test_deadline_override():
    device = SimpleNamespace(deadline_start=10, redfish=Mock())
    opts = SimpleNamespace(node_timeout=30, node_timeout_default=False)
    runtime._operation_budget(device, dell.XE9780(), "inventory", opts)
    device.redfish.set_deadline.assert_not_called()
    opts.node_timeout_default = True
    runtime._operation_budget(device, dell.XE9780(), "inventory", opts)
    device.redfish.set_deadline.assert_called_once_with(130)
    opts.action = "auto"
    runtime._operation_budget(device, dell.XE9780(), "fan", opts)
    device.redfish.set_deadline.assert_called_with(190)


@pytest.mark.parametrize("concurrent", [True, False])
def test_fan_offset_preserves_profile(monkeypatch, concurrent):
    waits = []
    pending = {}

    def wait(seconds):
        waits.append(seconds)
        if len(waits) == 20:
            attrs.update(pending)

    monkeypatch.setattr("time.sleep", wait)
    d = SimpleNamespace(vars={}, redfish=Mock())
    key = "ThermalSettings.1.FanSpeedOffset"
    profile = "ThermalSettings.1.ThermalProfile"
    attrs = {key: "Off", profile: "Maximum Performance"}
    manager = "/redfish/v1/Managers/iDRAC.Embedded.1"
    uri = manager + "/Oem/Dell/DellAttributes/System.Embedded.1"
    system = dict(Model="PowerEdge XE9780", Manufacturer="Dell Inc.",
                  Links={"ManagedBy": [{"@odata.id": manager}]})
    d.redfish.get.side_effect = {dell.SYSTEM: system, uri: {"Attributes": attrs}}.get
    calls = []

    def patch(path, body):
        assert path == uri and set(body["Attributes"]) == {key}
        calls.append(body["Attributes"][key])
        if len(calls) == 1:
            if concurrent:
                attrs[key] = "Low"
            return 412, {}
        if len(calls) == 2:
            pending.update(body["Attributes"])
        else:
            attrs.update(body["Attributes"])
        return 200, {}

    d.redfish.patch.side_effect = patch
    adapter = dell.XE9780()
    if concurrent:
        with pytest.raises(TransportError):
            adapter.fan_control(d, "max")
        assert calls == ["Max"] and attrs[key] == "Low"
    else:
        adapter.fan_control(d, "max")
        adapter.fan_control(d, "auto")
        assert calls == ["Max", "Max", "Off"]
        assert waits == [5] * 20
    assert attrs[profile] == "Maximum Performance"


def test_dual_system_identity(monkeypatch):
    runner, host, t = replay(next(r for r in CASES if r["layout"] == "hgx"), monkeypatch)
    identity = scan.read_identity(t)
    assert identity["model"] == "PowerEdge XE9780"
    assert identity["bmc_fw"] == "1.30.60.52"
    assert not t.missing
    t.requests.clear()
    scan.read_identity(t, {"system_id": "HGX_Baseboard_0"})
    assert t.requests[-1][0].endswith("/HGX_Baseboard_0")


def test_firmware_incomplete():
    device = SimpleNamespace(redfish=Mock())
    device.redfish.get.return_value = {"Members": [], "Members@odata.count": 2}
    with pytest.raises(TransportError, match="incomplete"):
        dell.XE9780().firmware_members(device, "/redfish/v1/UpdateService/FirmwareInventory")
