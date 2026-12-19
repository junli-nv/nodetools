import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from nodetools_runtime.commands import context
from nodetools_runtime import cli, oem
from nodetools_runtime.core import model, runtime
from nodetools_runtime.audit import redfish_snapshot
from nodetools_runtime.commands.arguments import parse_args
from nodetools_runtime.core.inventory import Host

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE, = (ROOT/"docs/hardware/hpe/generic/proliant-dl380-gen11/redfish-archives").glob("*.redfish.json.gz")
RECORDS = [r for r in json.loads((ROOT/"docs/certified-reads.json").read_text())["records"]
           if r["test"] == "tests/test_hpe_dl380_gen11.py"]


class Transport(redfish_snapshot.Replay):
    def set_deadline(self, deadline):
        pass


def prepare(record, monkeypatch, snapshot=None, overrides=None):
    snapshot = copy.deepcopy(snapshot or redfish_snapshot.load(ARCHIVE))
    transport = Transport(snapshot)
    monkeypatch.setattr(runtime, "Redfish", lambda *a, **k: transport)
    monkeypatch.setattr(runtime, "Ipmi", lambda *a, **k: SimpleNamespace(set_deadline=lambda x: None))
    def forbidden(*args, **kwargs):
        pytest.fail("known HPE read attempted startup discovery")
    monkeypatch.setattr(runtime.scan, "load", forbidden)
    config = dict(record["configuration"], **(overrides or {}))
    host = Host("fixture", "192.0.2.1", config, ["compute"])
    options = context.Options(parse_args([record["command"], host.name, *record["options"]]))
    options.timeout, options.node_timeout = 3, 10
    options.action = None
    cls = runtime.InfoRunner if record["capability"] in ("power", "macs", "vm", "bootorder") else runtime.Runner
    return cls(record["capability"], options), host, transport


@pytest.mark.parametrize("record", RECORDS, ids=lambda r:r["id"])
def test_exact_runtime_contract(record, monkeypatch):
    runner, host, transport = prepare(record, monkeypatch)
    result = runner._one(host)
    assert result["error"] is None
    rows = result.get("readings", result.get("lines"))
    assert len(rows) == record["expected_rows"]
    assert transport.requests == [(p,200) for p in record["direct_requests"]]
    if record["capability"] == "psu":
        assert all(r["input_watts"] is None and r["output_watts"] >= 0 for r in rows)
    if record["capability"] == "fan":
        assert {r["unit"] for r in rows} == {"Percent"}


@pytest.mark.parametrize("cap", ["fan", "psu", "temp"])
def test_incomplete_samples_fail(cap, monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == cap)
    snapshot = redfish_snapshot.load(ARCHIVE)
    kind = {"fan":"Fans", "psu":"PowerSupplies", "temp":"Temperatures"}[cap]
    snapshot["resources"][record["direct_requests"][0]]["body"][kind].pop()
    runner, host, _ = prepare(record, monkeypatch, snapshot)
    assert runner._one(host)["error"]


@pytest.mark.parametrize("cap,field,kind", [
    ("fan","Reading","Fans"),("psu","LastPowerOutputWatts","PowerSupplies"),
    ("temp","ReadingCelsius","Temperatures")])
def test_zero_is_valid(cap, field, kind, monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == cap)
    snapshot = redfish_snapshot.load(ARCHIVE)
    snapshot["resources"][record["direct_requests"][0]]["body"][kind][0][field] = 0
    runner, host, _ = prepare(record, monkeypatch, snapshot)
    result = runner._one(host)
    assert result["error"] is None
    assert result["readings"][0].get("output_watts", result["readings"][0]["value"]) == 0


def test_model_identifies_generic_without_gpu_alias():
    device = model.Device(Host("server", "192.0.2.1", {}, ["compute"]))
    device.identity = {"manufacturer":"HPE","model":"ProLiant DL380 Gen11"}
    assert model.platform_for(device) == "generic"
    assert model.generation_for(device) == "gen11"
    assert type(oem.for_device(device)).__name__ == "HpeDl380Gen11"
    device.identity["model"] = "Unverified HPE server"
    assert type(oem.for_device(device)).__name__ != "HpeDl380Gen11"


def test_hpe_lowercase_bios_uri_preserves_case_and_protection():
    path = "/redfish/v1/systems/1/bios/settings"
    assert redfish_snapshot.resource_path(path) == path
    assert redfish_snapshot.resource_path("/redfish/v1/accountservice/Accounts/1") is None
    assert redfish_snapshot.resource_path("/redfish/v1/systems/../Accounts/1") is None


@pytest.mark.parametrize("cap", ["fan","psu"])
def test_bulk_jobs_200_accounts_for_every_node_and_closes_transports(cap, monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == cap)
    runner, _, _ = prepare(record, monkeypatch)
    runner.options.jobs = 200
    original = redfish_snapshot.load(ARCHIVE)
    path = record["direct_requests"][0]
    small = dict(original, resources={path:original["resources"][path]})
    transports = {}
    class RF(Transport):
        closed = False
        def close(self):
            self.closed = True
    def factory(address, *args, **kwargs):
        data = copy.deepcopy(small)
        if address == "192.0.2.7":
            kind = "Fans" if cap == "fan" else "PowerSupplies"
            data["resources"][path]["body"][kind].pop()
        transport = RF(data)
        transports[address] = transport
        return transport
    monkeypatch.setattr(runtime, "Redfish", factory)
    hosts = [Host("node%03d"%i,"192.0.2."+str(i),dict(record["configuration"]),["compute"])
             for i in range(1,206)]
    results = runner.run(hosts)
    assert len(results) == 205 and len({r["name"] for r in results}) == 205
    assert sum(r["error"] is not None for r in results) == 1
    assert next(r for r in results if r["error"])["name"] == "node007"
    assert all(len(r["readings"]) == record["expected_rows"] for r in results if not r["error"])
    assert len(transports) == 205 and all(t.closed for t in transports.values())
    assert all(t.requests == [(path,200)] for address,t in transports.items() if address != "192.0.2.7")


def test_monitor_preserves_unknown_psu_input_and_requires_node_power(monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == "monitor")
    runner, host, _ = prepare(record, monkeypatch)
    result = runner._one(host)
    assert result["error"] is None
    assert len([r for r in result["readings"] if r["kind"] == "psu" and r["value"] is None]) == 2
    snapshot = redfish_snapshot.load(ARCHIVE)
    snapshot["resources"]["/redfish/v1/Chassis/1/Power"]["body"]["PowerControl"] = []
    runner, host, _ = prepare(record, monkeypatch, snapshot)
    assert runner._one(host)["error"]


@pytest.mark.parametrize("cap", ["fan","psu","temp"])
def test_explicit_chassis_never_reads_default_chassis(cap, monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == cap)
    runner, host, transport = prepare(record, monkeypatch, overrides={"chassis_id":"Other"})
    assert runner._one(host)["error"]
    assert not any("/Chassis/1/" in path for path,_ in transport.requests)


@pytest.mark.parametrize("value,expected", [("b-200","b200"),("GB-300","gb300"),
                                           ("gen10plus","gen10plus")])
def test_generation_aliases_remain_canonical(value, expected):
    device = model.Device(Host("server","192.0.2.1",{"generation":value},["compute"]))
    assert model.generation_for(device) == expected


@pytest.mark.parametrize("cap", ["fan", "psu", "temp", "inlet", "monitor", "power", "vm", "macs", "bootorder"])
def test_oem_default_resource_ids_work(cap, monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == cap)
    runner, host, transport = prepare(record, monkeypatch,
        overrides={"system_id": None, "manager_id": None, "chassis_id": None})
    result = runner._one(host)
    assert result["error"] is None
    assert transport.requests == [(p, 200) for p in record["direct_requests"]]


@pytest.mark.parametrize("cap", ["fan", "psu", "temp"])
def test_wrong_resource_identity_is_rejected(cap, monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == cap)
    snapshot = redfish_snapshot.load(ARCHIVE)
    snapshot["resources"][record["direct_requests"][0]]["body"]["@odata.id"] = "/redfish/v1/Chassis/Other/Thermal"
    runner, host, _ = prepare(record, monkeypatch, snapshot)
    assert runner._one(host)["error"]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), True])
@pytest.mark.parametrize("cap,kind,field", [
    ("fan", "Fans", "Reading"), ("temp", "Temperatures", "ReadingCelsius"),
    ("psu", "PowerSupplies", "LastPowerOutputWatts"),
])
def test_nonfinite_or_boolean_readings_fail(cap,kind,field,value,monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == cap)
    snapshot = redfish_snapshot.load(ARCHIVE)
    snapshot["resources"][record["direct_requests"][0]]["body"][kind][0][field] = value
    runner, host, _ = prepare(record, monkeypatch, snapshot)
    assert runner._one(host)["error"]


def test_fan_alarm_is_preserved(monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == "fan")
    snapshot = redfish_snapshot.load(ARCHIVE)
    snapshot["resources"][record["direct_requests"][0]]["body"]["Fans"][0]["Status"]["Health"] = "Critical"
    runner,host,_ = prepare(record,monkeypatch,snapshot)
    result=runner._one(host)
    assert result["error"] is None
    assert result["readings"][0]["health"] == "Critical"
