"""B200 production contracts backed by the matching sanitized capture."""
import copy
import json
from pathlib import Path
import pytest
from nodetools_runtime.commands import context
from nodetools_runtime import cli
from nodetools_runtime.audit import redfish_snapshot
from nodetools_runtime.core import runtime
from nodetools_runtime.commands.arguments import parse_args
from nodetools_runtime.core.inventory import Host

ROOT = Path(__file__).resolve().parents[1]
ARCHIVES = ROOT / "docs/hardware/smc/hgx/sys-822gs-nbrt/redfish-archives"
RECORDS = [r for r in json.loads((ROOT / "docs/certified-reads.json").read_text())["records"]
           if r["test"] == "tests/test_smc_b200_reads.py"]
ARCHIVE = ARCHIVES / RECORDS[0]["fixture"]

def setup(monkeypatch, command, *flags, data=None, **variables):
    snap = copy.deepcopy(data or redfish_snapshot.load(ARCHIVE))
    transport = redfish_snapshot.Replay(snap)
    monkeypatch.setattr(runtime, "Redfish", lambda *a, **k: transport)
    monkeypatch.setattr(runtime, "Ipmi", lambda *a, **k: None)
    monkeypatch.setattr(runtime.scan, "load", lambda *a, **k: pytest.fail("Unexpected startup discovery"))
    host = Host("sample", "192.0.2.1", dict(snap["device"], **variables), ["compute"])
    args = parse_args([command, host.name, *flags])
    options = context.Options(args)
    action = getattr(args, "action", None) or getattr(args, "action_opt", None)
    options.action = None if action in context._READ_WORDS else action
    return host, options, transport

@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r["id"])
def test_sensor_runtime_contract(record, monkeypatch):
    host, options, transport = setup(monkeypatch, record["command"])
    result = runtime.Runner(record["capability"], options)._one(host)
    assert not result["error"]
    assert len(result["readings"]) == record["expected_rows"]
    assert transport.requests == [(p, 200) for p in record["direct_requests"]]

def test_explicit_temperature_zero_and_absent(monkeypatch):
    snap = redfish_snapshot.load(ARCHIVE)
    path = "/redfish/v1/Chassis/other/Thermal"
    value = copy.deepcopy(snap["resources"]["/redfish/v1/Chassis/1/Thermal"])
    value["body"]["Temperatures"][0]["ReadingCelsius"] = 0
    snap["resources"][path] = value
    host, options, transport = setup(monkeypatch, "nodetemp", data=snap, temp_chassis_id="other")
    result = runtime.Runner("temp", options)._one(host)
    assert not result["error"] and result["readings"][0]["value"] == 0
    assert any(r["value"] == "NA" and r["health"] == "Absent" for r in result["readings"])
    assert transport.requests == [(path, 200)]

@pytest.mark.parametrize("action,path", [
    ("status", "/redfish/v1/Systems/1/LogServices/Log1/Entries?$top=256"),
    ("bmc", "/redfish/v1/Managers/1/LogServices/Log1/Entries?$top=256"),
    ("hmc", "/redfish/v1/Managers/HGX_BMC_0/LogServices/EventLog/Entries?$top=256"),
])
def test_distinct_log_sources(monkeypatch, action, path):
    snap = redfish_snapshot.load(ARCHIVE)
    snap["resources"][path] = {"status": 200, "body": {"Members": [], "Members@odata.count": 0}}
    host, options, transport = setup(monkeypatch, "nodeeventlog", action, data=snap)
    def get(requested, **kwargs):
        transport.requests.append((requested, 200))
        assert requested == path
        return {"Members": [], "Members@odata.count": 0}
    transport.get = get
    result = runtime.InfoRunner("eventlog", options)._one(host)
    assert not result["error"] and not result["lines"]
    assert transport.requests == [(path, 200)]

def test_mac_mapping_preserves_down_zero_and_virtual(monkeypatch):
    host, options, transport = setup(monkeypatch, "nodemacs")
    result = runtime.InfoRunner("macs", options)._one(host)
    assert not result["error"] and len(result["lines"]) == 15
    lines = result["lines"]
    assert all(f"slot={i+1},port=1" in lines[i] for i in range(8))
    assert "slot=9,port=1,pci=46:00.0" in lines[8]
    assert "slot=9,port=2,pci=46:00.1" in lines[9]
    assert "LinkDown,0," in lines[11] and "slot=0,port=2" in lines[11]
    assert "00:00:00:00:00:00" in lines[12] and "source=virtual" in lines[12]
    assert "source=bmc" in lines[13] and "source=virtual" in lines[14]
    assert not transport.missing and not transport.failed

@pytest.mark.parametrize("incomplete", [False, True])
def test_full_hardware_enumeration_or_error(monkeypatch, incomplete):
    snap = redfish_snapshot.load(ARCHIVE)
    if incomplete:
        snap["resources"]["/redfish/v1/Chassis"]["body"]["Members"].pop()
    host, options, transport = setup(monkeypatch, "nodeinventory", "--details", data=snap)
    result = runtime.InfoRunner("inventory", options)._one(host)
    if incomplete:
        assert "incomplete hardware inventory collection" in result["error"]
    else:
        assert not result["error"] and len(result["lines"]) == 42
        assert not transport.missing and not transport.failed

def test_missing_fixed_temperature_is_not_silent_success(monkeypatch):
    snap = redfish_snapshot.load(ARCHIVE)
    snap["resources"].pop("/redfish/v1/Chassis/1/Thermal")
    host, options, transport = setup(monkeypatch, "nodetemp", data=snap)
    result = runtime.Runner("temp", options)._one(host)
    assert result["error"] and not result["readings"]
    assert transport.requests[0][0] == "/redfish/v1/Chassis/1/Thermal"
    assert transport.missing

def test_firmware_show_uses_recorded_fixed_pages(monkeypatch):
    from nodetools_runtime.audit import read_audit
    host, options, transport = setup(monkeypatch, "nodeinventory")
    original = runtime.build_device
    def build(h, o, *a, **kw):
        kw.update(apply_deadline=False, load_profile=False)
        return original(h, o, *a, **kw)
    monkeypatch.setattr(runtime, "build_device", build)
    case = next(c for c in read_audit.cases_for("compute") if c["id"] == "nodefw/show")
    result = read_audit.run_case(host, case)
    assert result["error"] is None and result["rows"] == 81
    base = "/redfish/v1/UpdateService/FirmwareInventory?$expand=.&$top=16"
    expected = ["/redfish/v1/Systems/1", "/redfish/v1/Managers/1", base]
    expected += [base + "&$skip=" + str(n) for n in (16, 32, 48, 64)]
    assert transport.requests == [(p, 200) for p in expected]
    assert not transport.missing and not transport.failed


def test_os_supplement_has_unique_serial_joins_and_physical_macs():
    sample = json.loads((ARCHIVES.parent / "os-evidence/inventory.json").read_text())
    snap = redfish_snapshot.load(ARCHIVE)
    adapters = snap["resources"]["/redfish/v1/Chassis/1/NetworkAdapters?$expand=."]["body"]["Members"]
    by_id = {str(a["Id"]): a for a in adapters}
    joins = sample["adapter_pci"]
    assert {r["adapter"] for r in joins} == {str(n) for n in range(1, 10)}
    assert len({r["pci"] for r in joins}) == 9
    for row in joins:
        assert row["SerialNumber"] == by_id[row["adapter"]]["SerialNumber"]
        assert len([r for r in sample["rdma"]
                    if r["SerialNumber"] == row["SerialNumber"] and r["pci"] == row["pci"]]) == 1
    macs = {r["MACAddress"] for r in sample["ethernet_permanent_macs"]}
    host_macs = {r["MACAddress"] for r in snap["resources"][
        "/redfish/v1/Systems/1/EthernetInterfaces?$expand=."]["body"]["Members"]}
    assert len(macs) == 4 and macs <= host_macs
    assert len(sample["gpu"]) == len({r["pci"] for r in sample["gpu"]}) == 8
    assert all(0 <= r["power_w"] <= r["power_limit_w"] for r in sample["gpu"])
    assert sample["host_boot_id_unchanged"]


def test_mac_mapping_respects_all_explicit_resource_ids(monkeypatch):
    snap = redfish_snapshot.load(ARCHIVE)
    encoded = json.dumps(snap)
    for old, new in (("/Systems/1", "/Systems/SelectedSystem"),
                     ("/Managers/1", "/Managers/SelectedManager"),
                     ("/Chassis/1", "/Chassis/SelectedChassis")):
        encoded = encoded.replace(old, new)
    selected = dict(system_id="SelectedSystem", manager_id="SelectedManager",
                    chassis_id="SelectedChassis")
    host, options, transport = setup(monkeypatch, "nodemacs", data=json.loads(encoded), **selected)
    result = runtime.InfoRunner("macs", options)._one(host)
    assert not result["error"] and len(result["lines"]) == 15
    assert "slot=9,port=1,pci=46:00.0" in result["lines"][8]
    assert "source=bmc" in result["lines"][13]
    assert not transport.missing and not transport.failed
    paths = [p for p, _ in transport.requests]
    assert paths[0] == "/redfish/v1/Systems/SelectedSystem"
    assert any(p.startswith("/redfish/v1/Managers/SelectedManager/") for p in paths)
    assert any(p.startswith("/redfish/v1/Chassis/SelectedChassis/") for p in paths)
    assert not any(p.startswith(("/redfish/v1/Systems/1/", "/redfish/v1/Managers/1/",
                                 "/redfish/v1/Chassis/1/")) for p in paths)
