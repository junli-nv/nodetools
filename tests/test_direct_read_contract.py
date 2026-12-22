import copy
import json
import re
from pathlib import Path

import pytest

from nodetools_runtime.commands import context
from nodetools_runtime import cli, oem
from nodetools_runtime.core import model, runtime
from nodetools_runtime.commands.arguments import parse_args
from nodetools_runtime.caps import common, psu
from nodetools_runtime.core.inventory import Host

ROOT = Path(__file__).resolve().parents[1]
# Standalone management CLIs have their own production-entrypoint contracts.
RECORDS = [r for r in json.loads((ROOT / "docs/certified-reads.json").read_text())["records"]
           if r["test"] == "tests/test_direct_read_contract.py"]
SMC = next(r for r in RECORDS if r["id"] == "smc_gb300_psu")
PDB = "/redfish/v1/Chassis/PDB_0/Sensors/"
SHELF = "/redfish/v1/Chassis/powershelf/PowerSubsystem/PowerSupplies"


class Transport:
    transport_errors = 0

    def __init__(self, data):
        self.data = data
        self.requests = []

    def get(self, path):
        self.requests.append(path)
        return copy.deepcopy(self.data.get(path))

    def set_deadline(self, deadline):
        pass

    def close(self):
        pass


class Ipmi:
    def __init__(self, *args, **kwargs):
        pass

    def set_deadline(self, deadline):
        pass

    def sdr(self, *args):
        raise AssertionError("Unexpected IPMI on a certified read")


def prepare(record, monkeypatch):
    nvos_stdout = None
    if record["fixture"] == "nvl_gb300_n5500_8800021961":
        fixture = ROOT / "tests/fixtures/certified" / (record["fixture"] + ".json")
        nvos_stdout = json.loads(fixture.read_text())[record["direct_requests"][0]]
        data = {}
    elif record["fixture"] == "dgx_b300_010144":
        from nodetools_runtime.audit import redfish_snapshot
        folder = ROOT / "docs/hardware/nvidia/hgx/dgx-b300/redfish-archives"
        snapshot = redfish_snapshot.load(next(folder.glob("*.redfish.json.gz")))
        data = {path: entry["body"] for path, entry in snapshot["resources"].items()}
    elif record["fixture"].startswith(("hgx_b300_", "nvl_gb300_")):
        fixture = ROOT / "tests/fixtures/certified" / (record["fixture"] + ".json")
        data = json.loads(fixture.read_text())
    elif record["fixture"] == "smc_gb300_psu":
        data = {}
        for i in range(2):
            ident = "PDB_0_HSC_{}_Pwr_0".format(i)
            data[PDB + ident] = {
                "Id": ident, "Name": "PDB 0 HSC {} Pwr 0".format(i),
                "ReadingType": "Power", "ReadingUnits": "W",
                "Reading": 0.0 if i == 0 else 950.0, "Status": {"Health": "OK"},
            }
    elif record["fixture"] in ("liteon_pf1333_psu", "liteon_pf1333_psu_details"):
        data = {SHELF + "?$expand=.": {
            "Members": [{"@odata.id": SHELF + "/" + str(i)} for i in range(6)]
        }}
        for i in range(6):
            data[SHELF + "/" + str(i)] = {
                "@odata.id": SHELF + "/" + str(i), "Id": str(i),
                "Name": "PSU " + str(i), "SerialNumber": "SERIAL-" + str(i),
                "Status": {"Health": "OK"},
            }
        data["/redfish/v1/Chassis/powershelf/Power"] = {"PowerSupplies": [
            {"MemberId": "powerdevice" + str(i), "SerialNumber": "SERIAL-" + str(i),
             "PowerInputWatts": 900.0 + i} for i in range(6)
        ]}
    elif record["fixture"] in (
        "smc_gb300_fan", "smc_gb300_temp", "smc_gb300_inlet", "smc_gb300_monitor",
        "liteon_pf1333_fan", "liteon_pf1333_temp",
    ):
        family = record["fixture"].rsplit("_", 1)[0]
        data = json.loads((ROOT / "tests/fixtures/certified" / (family + ".json")).read_text())
        if record["capability"] in ("inlet", "monitor"):
            sensors = data["/redfish/v1/Chassis/Chassis_0/Sensors?$expand=."]["Members"]
            for sensor in sensors:
                data[sensor["@odata.id"]] = sensor
            for i in range(2):
                ident = "PDB_0_HSC_{}_Pwr_0".format(i)
                data[PDB+ident] = {"Id":ident, "ReadingType":"Power",
                    "ReadingUnits":"W", "Reading":900.0, "Status":{"Health":"OK"}}
        if record["fixture"] == "smc_gb300_monitor":
            data.update(json.loads((ROOT / "tests/fixtures/certified/smc_gb300_gpu_power.json").read_text()))
    elif record["fixture"] == "nvidia_n5500_temp":
        data = json.loads((ROOT / "tests/fixtures/certified/nvidia_n5500_sensors.json").read_text())
    elif record["fixture"] == "nvidia_n5500_hsc":
        data = {}
        nvos_stdout = "49911 3927 182830000 0 0 0 0 0 0 0"
    else:
        raise AssertionError("Certification has no independent transport fixture")
    transport = Transport(data)
    if nvos_stdout is not None:
        from types import SimpleNamespace
        def ssh(host, options, command, deadline):
            marker = "nvos:lm5066i-vin-iin-pin" if command == runtime.nvos._HSC else "nvos:" + command
            assert marker == record["direct_requests"][0]
            transport.requests.append(marker)
            return SimpleNamespace(returncode=0, stdout=nvos_stdout, stderr="")
        monkeypatch.setattr(runtime.nvos, "_ssh", ssh)
    monkeypatch.setattr(runtime, "Redfish", lambda *args, **kwargs: transport)
    monkeypatch.setattr(runtime, "Ipmi", Ipmi)
    def forbidden_profile(*args):
        raise AssertionError("Startup discovery is forbidden on the certified normal path")
    monkeypatch.setattr(runtime.scan, "load", forbidden_profile)
    host = Host("fixture-01", "192.0.2.1", dict(record["configuration"]),
                [record["configuration"]["role"]])
    args = parse_args([record["command"], host.name, *record.get("options", [])])
    options = context.Options(args)
    options.timeout = 3
    options.timeout_explicit = True
    options.node_timeout = 10
    info = record["capability"] in {"macs", "inventory", "eventlog", "power"}
    if info:
        options.action = getattr(args, "action", None) or getattr(args, "action_opt", None)
    runner = runtime.InfoRunner if info else runtime.Runner
    return runner(record["capability"], options), host, transport


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r["id"])
def test_certified_read_uses_exact_runtime_request_contract(record, monkeypatch):
    runner, host, transport = prepare(record, monkeypatch)
    result = runner._one(host)
    assert result["error"] is None
    rows = result.get("lines", result.get("readings"))
    assert len(rows) == record["expected_rows"]
    assert transport.requests == record["direct_requests"]
    assert len(transport.requests) == record["request_count"]
    counts = {
        "dgx_b300_fan": 1, "dgx_b300_psu": 25, "dgx_b300_inlet": 1,
        "smc_gb300_psu": 2, "liteon_pf1333_psu": 1, "liteon_pf1333_psu_details": 8,
        "smc_gb300_fan": 1, "smc_gb300_temp": 9,
        "smc_gb300_inlet": 1, "smc_gb300_monitor": 2, "nvidia_n5500_temp": 3, "nvidia_n5500_hsc": 1,
        "liteon_pf1333_fan": 1, "liteon_pf1333_temp": 1,
        "wistron_gb300_fan": 1, "wistron_gb300_psu": 2,
        "wistron_gb300_inlet": 1, "wistron_gb300_monitor": 4,
        "delta_gb300_fan": 1, "delta_gb300_psu": 13, "wistron_gb300_macs": 2,
        "nvidia_n5500_1961_psu": 1, "nvidia_n5500_1961_temp": 1,
        "wistron_gb300_inventory": 45, "wistron_gb300_temp": 14, "wistron_gb300_eventlog": 1,
        "delta_gb300_temp": 1, "delta_gb300_power": 1,
        "delta_gb300_eventlog": 3, "delta_gb300_inventory": 1,
    }
    if record["fixture"].startswith("hgx_b300_"):
        vendor = record["configuration"]["oem"]
        counts[record["id"]] = {
            "fan": 1, "temp": 1, "inlet": 1, "psu": 8 if vendor == "smc" else 1,
            "monitor": 3 if vendor == "smc" else 1, "macs": 11 if vendor == "smc" else 31,
        }[record["capability"]]
    key = record["fixture"] if record["id"].startswith("liteon_pf1333_7rb_") else record["id"]
    assert record["request_count"] == counts[key]
    assert record["status"] == "verified"
    assert record["model"] and record["bmc_firmware"] and record["unverified_scope"]
    if record["id"] == "dgx_b300_psu":
        assert {r["id"] for r in rows} == {"PSU_" + str(i) for i in range(12)}
        assert all(row["health"] == "OK" for row in rows)
        for row, member in zip(rows, transport.data[transport.requests[0]]["Members"]):
            assert row["input_watts"] is None
            assert row["output_watts"] == member["Metrics"]["OutputPowerWatts"]["Reading"]
    elif record["capability"] == "psu":
        assert all(r.get("input_watts") is not None for r in result["readings"])
    elif record["capability"] == "macs":
        assert all(re.search(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", row, re.I) for row in rows)
        if record["fixture"].startswith("hgx_b300_"):
            assert "/redfish/v1/Managers/1/EthernetInterfaces" in transport.requests
            expected_fields = 6 if record["configuration"]["oem"] == "smc" else 8
            assert all(len(row.split(": ", 1)[1].split(",")) == expected_fields for row in rows[:-2])
            assert len(rows) == (9 if expected_fields == 6 else 18)
    elif record["fixture"].startswith("hgx_b300_") and record["capability"] == "fan":
        assert all(row.get("unit") == "RPM" for row in rows)
    elif not record["fixture"].startswith("hgx_b300_") and record["capability"] in ("fan", "temp"):
        units = {}
        for row in result["readings"]:
            units[row["unit"]] = units.get(row["unit"], 0) + 1
        expected = {
            "dgx_b300_fan": {"RPM": 64},
            "smc_gb300_fan": {"%": 8, "RPM": 16},
            "smc_gb300_temp": {"Cel": 50},
            "nvidia_n5500_temp": {"Cel": 3},
            "liteon_pf1333_fan": {"RPM": 6},
            "liteon_pf1333_temp": {"Cel": 21},
            "wistron_gb300_fan": {"RPM": 16}, "delta_gb300_fan": {"RPM": 12},
            "nvidia_n5500_1961_temp": {"°C": 8},
            "wistron_gb300_temp": {"Cel": 57}, "delta_gb300_temp": {"Cel": 33},
        }
        key = record["fixture"] if record["id"].startswith("liteon_pf1333_7rb_") else record["id"]
        assert units == expected[key]
        if key == "smc_gb300_fan":
            from nodetools_runtime.core.report import render
            speeds = render([result], fan_speeds=True)[0].split(": ", 1)[1].split(",")
            assert len(speeds) == 16
            rpm = [r["value"] for r in rows if r["unit"] == "RPM"]
            assert all(float(value).is_integer() for value in rpm)
            assert speeds == [str(int(value)) for value in rpm]
            details = render([result], details=True)
            assert len(details) == 24
            assert sum(",%," in line for line in details) == 8
            assert sum(",RPM," in line for line in details) == 16


@pytest.mark.parametrize("fault", [
    "missing", "wrong_id", "wrong_unit", "wrong_type", "wrong_resource",
    "null", "nan", "bool", "not_an_object",
])
def test_invalid_fixed_set_falls_back_only_after_all_direct_reads(fault, monkeypatch):
    runner, host, transport = prepare(SMC, monkeypatch)
    path = SMC["direct_requests"][0]
    if fault == "missing":
        del transport.data[path]
    elif fault == "not_an_object":
        transport.data[path] = []
    else:
        field, value = {
            "wrong_id": ("Id", "wrong"),
            "wrong_unit": ("ReadingUnits", "A"),
            "wrong_type": ("ReadingType", "Temperature"),
            "wrong_resource": ("@odata.id", "/redfish/v1/Chassis/wrong/Sensors/wrong"),
            "null": ("Reading", None),
            "nan": ("Reading", float("nan")),
            "bool": ("Reading", True),
        }[fault]
        transport.data[path][field] = value
    fallback_calls = []
    def fallback(device, endpoint=None):
        assert transport.requests == SMC["direct_requests"]
        fallback_calls.append(device.name)
        return [common.reading("fallback", "fallback", 7, input_watts=7)]
    monkeypatch.setattr(psu, "_from_power_supplies", fallback)
    result = runner._one(host)
    assert result["error"].startswith("incomplete psu data:")
    assert [r["id"] for r in result["readings"]] == ["fallback"]
    assert fallback_calls == [host.name]


def test_zero_and_critical_health_do_not_trigger_discovery(monkeypatch):
    runner, host, transport = prepare(SMC, monkeypatch)
    transport.data[SMC["direct_requests"][0]]["Status"]["Health"] = "Critical"
    host.vars["manager_id"] = "BMC_0i"
    result = runner._one(host)
    assert result["error"] is None
    assert transport.requests == SMC["direct_requests"]
    assert result["readings"][0]["input_watts"] == 0
    assert result["readings"][0]["health"] == "Critical"


@pytest.mark.parametrize("selected", ["PDB_0", "custom"])
def test_explicit_chassis_selection_is_preserved(selected, monkeypatch):
    runner, host, transport = prepare(SMC, monkeypatch)
    host.vars["chassis_id"] = selected
    if selected == "custom":
        def fallback(device, endpoint=None):
            assert device.vars["chassis_id"] == "custom"
            assert transport.requests == []
            return [common.reading("selected", "selected", 7)]
        monkeypatch.setattr(psu, "_from_power_supplies", fallback)
    result = runner._one(host)
    assert result["error"] is None
    assert transport.requests == (SMC["direct_requests"] if selected == "PDB_0" else [])


@pytest.mark.parametrize("generation", ["gb200", None])
def test_unverified_generation_keeps_discovery(generation, monkeypatch):
    runner, host, _ = prepare(SMC, monkeypatch)
    if generation is None:
        host.vars.pop("generation")
    else:
        host.vars["generation"] = generation
    assert runner._needs_profile(host)
    assert not getattr(oem.for_device(model.Device(host)), "psu_read_sensors", ())


def test_new_fixed_capabilities_require_executable_certification():
    manifest = json.loads((ROOT / "docs/certified-reads.json").read_text())
    legacy = {(adapter, cap) for adapter, caps in manifest["legacy_unreviewed"].items()
              for cap in caps}
    certified = {(r["adapter"], r["capability"]) for r in manifest["records"]
                 if r["status"] == "verified" and r["capability"] not in {"macs", "power", "eventlog", "inventory", "firmware", "vm", "bootorder"}}
    certified.update((r["replay_without_model"], r["capability"]) for r in manifest["records"]
                     if r["status"] == "verified" and "replay_without_model" in r)
    declared = set()
    for registry in (oem._MODULES, oem._PLATFORM_MODULES, oem._ROLE_MODULES, oem._HGX_READ_MODELS, oem._GENERIC_READ_MODELS):
        for adapter in registry.values():
            name = type(adapter).__module__ + "." + type(adapter).__name__
            declared.update((name, cap) for cap in (*getattr(adapter, "info_fixed_caps", ()),
                                                     *getattr(adapter, "inventory_fixed_caps", ()),
                                                     *getattr(adapter, "nvos_fixed_caps", ())))
    assert not legacy & certified
    assert declared == legacy | certified
    # Standalone firmware CLI contracts are separate from sensor Runner caps.
    firmware_declared = set()
    for registry in (oem._MODULES, oem._PLATFORM_MODULES, oem._ROLE_MODULES, oem._HGX_READ_MODELS, oem._GENERIC_READ_MODELS):
        for adapter in registry.values():
            if hasattr(adapter, "firmware_page_size"):
                name = type(adapter).__module__ + "." + type(adapter).__name__
                firmware_declared.add((name, "firmware"))
    firmware_certified = {(r["adapter"], r["capability"]) for r in manifest["records"]
                          if r["status"] == "verified" and r["capability"] == "firmware"}
    assert firmware_declared == firmware_certified
    for record in manifest["records"]:
        host = Host("fixture-01", "192.0.2.1", record["configuration"])
        adapter = oem.for_device(model.Device(host), configured_read=True)
        assert type(adapter).__module__ + "." + type(adapter).__name__ == record["adapter"]
        assert (ROOT / record["test"]).is_file()


def test_declared_null_temperature_slots_are_explicitly_unavailable(monkeypatch):
    record = next(r for r in RECORDS if r["id"] == "smc_gb300_temp")
    runner, host, transport = prepare(record, monkeypatch)
    result = runner._one(host)
    assert result["error"] is None
    unavailable = [r for r in result["readings"] if r.get("available") is False]
    assert len(unavailable) == 4
    assert all("SSD" in r["id"] and r["health"] == "Unknown" for r in unavailable)
    assert transport.requests == record["direct_requests"]


def test_compute_macs_incomplete_collection_fails(monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == "macs"
                  and r["configuration"]["oem"] == "smc")
    runner, host, transport = prepare(record, monkeypatch)
    first = record["direct_requests"][0]
    second = first.split("?")[0] + "?$skip=2"
    transport.data[first]["Members@odata.nextLink"] = second
    result = runner._one(host)
    assert not result["lines"]
    assert "no data at" in result["error"] or "collection" in result["error"]
    assert transport.requests == [*record["direct_requests"][:8], second + "&$expand=.", second]


def test_compute_macs_falls_back_to_unexpanded_ethernet_collection(monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == "macs"
                  and r["configuration"]["oem"] == "smc")
    runner, host, transport = prepare(record, monkeypatch)
    expanded = record["direct_requests"][0]
    base = expanded.split("?")[0]
    member = base + "/1"
    del transport.data[expanded]
    transport.data[base] = {"Members": [{"@odata.id": member}], "Members@odata.count": 1}
    transport.data[member] = {"Id": "1", "MACAddress": "02:00:00:00:00:11"}
    result = runner._one(host)
    assert result["error"] is None
    assert result["lines"][0] == "fixture-01: 1,null,null,02:00:00:00:00:11,null,null"
    assert len(result["lines"]) == 3
    assert transport.requests == [expanded, base, member, *record["direct_requests"][-3:]]


def test_kaytus_compute_macs_fails_when_advertised_port_is_unreadable(monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == "macs"
                  and r["configuration"]["oem"] == "kaytus")
    runner, host, transport = prepare(record, monkeypatch)
    port = next(path for path in record["direct_requests"] if "/NetworkPorts/" in path)
    del transport.data[port]
    result = runner._one(host)
    assert not result["lines"]
    assert f"no data at {port}" in result["error"]
    assert transport.requests[-1] == port


def test_kaytus_empty_pending_bios_is_successful(monkeypatch):
    record = next(r for r in RECORDS if r["capability"] == "macs"
                  and r["configuration"]["oem"] == "kaytus")
    _, host, transport = prepare(record, monkeypatch)
    path = "/redfish/v1/Systems/1/Bios/Settings"
    transport.data[path] = {"Attributes": {}}
    options = context.Options(parse_args(["nodebios", host.name, "pending"]))
    options.timeout, options.node_timeout, options.action = 3, 10, "pending"
    result = runtime.InfoRunner("bios", options)._one(host)
    assert result["error"] is None
    assert result["lines"] == ["fixture-01: No pending BIOS settings"]
    assert transport.requests == [path]


@pytest.mark.parametrize("use_fallback", [False, True])
def test_wistron_hsc_reads_keep_zero_and_alarm(use_fallback, monkeypatch):
    record = next(r for r in RECORDS if r["id"] == "wistron_gb300_psu")
    runner, host, transport = prepare(record, monkeypatch)
    paths = record["direct_requests"]
    collection = "/redfish/v1/Chassis/PDB_0/Sensors?$expand=."
    if use_fallback:
        transport.data[paths[0]]["ReadingUnits"] = "A"
        details = transport.data[collection]["Members"]
        sensor = next(entry for entry in details if entry["@odata.id"] == paths[0])
    else:
        sensor = transport.data[paths[0]]
    sensor.update(Reading=0, Status={"State": "Enabled", "Health": "Critical"})
    result = runner._one(host)
    assert result["error"] is None
    assert len(result["readings"]) == 2
    assert result["readings"][0]["input_watts"] == 0
    assert result["readings"][0]["health"] == "Critical"
    assert transport.requests == paths + ([collection] if use_fallback else [])


def test_wistron_hsc_does_not_accept_an_incomplete_fallback(monkeypatch):
    record = next(r for r in RECORDS if r["id"] == "wistron_gb300_psu")
    runner, host, transport = prepare(record, monkeypatch)
    paths = record["direct_requests"]
    collection = "/redfish/v1/Chassis/PDB_0/Sensors?$expand=."
    transport.data.pop(paths[0])
    members = transport.data[collection]["Members"]
    transport.data[collection]["Members"] = [entry for entry in members if entry["@odata.id"] != paths[0]]
    assert runner._one(host)["error"]
    assert transport.requests == paths + [collection]


@pytest.mark.parametrize("record_id", ["wistron_gb300_fan", "delta_gb300_fan"])
def test_nvl_fixed_fan_honors_selected_chassis(record_id, monkeypatch):
    record = next(r for r in RECORDS if r["id"] == record_id)
    runner, host, transport = prepare(record, monkeypatch)
    host.vars["chassis_id"] = "Selected"
    alternate = re.sub(r"/Chassis/[^/]+", "/Chassis/Selected", record["direct_requests"][0])
    transport.data[alternate] = transport.data[record["direct_requests"][0]]
    assert runner._one(host)["error"] is None
    assert transport.requests == [alternate]


@pytest.mark.parametrize("selected", [None, "HostSystem"])
def test_wistron_default_mac_uses_scoped_boot_options_fallback(selected, monkeypatch):
    record = next(r for r in RECORDS if r["id"] == "wistron_gb300_macs")
    runner, host, transport = prepare(record, monkeypatch)
    expanded = record["direct_requests"][0]
    if selected:
        host.vars["system_id"] = selected
    target = expanded.replace("/system/", "/" + (selected or "system") + "/")
    plain = target.split("?", 1)[0]
    payload = transport.data.pop(expanded)
    if selected:
        payload = json.loads(json.dumps(payload).replace("/Systems/system/", "/Systems/" + selected + "/"))
    transport.data[plain] = payload
    result = runner._one(host)
    assert result["error"] is None
    assert len(result["lines"]) == 10
    assert transport.requests == [target, plain, record["direct_requests"][1]]


def test_wistron_fan_retries_direct_path_before_scoped_fallback(monkeypatch):
    record = next(record for record in RECORDS if record["id"] == "wistron_gb300_fan")
    runner, host, transport = prepare(record, monkeypatch)
    original_get = transport.get

    def transient_timeout(path):
        if not transport.requests:
            transport.requests.append(path)
            transport.timeout_reason = "Redfish read timed out"
            return None
        transport.timeout_reason = None
        return original_get(path)

    monkeypatch.setattr(transport, "get", transient_timeout)
    result = runner._one(host)
    assert result["error"] is None
    assert len(result["readings"]) == 16
    assert transport.requests == record["direct_requests"] * 2


def test_fixed_event_log_reads_next_page_and_resolves_members():
    from types import SimpleNamespace

    from nodetools_runtime.subjects.common import entries

    path = "/redfish/v1/Managers/BMC_0/LogServices/EventLog/Entries"
    next_page = path + "?$skip=1"
    detail = path + "/2"
    first = {"Id": "1", "Message": "First event"}
    second = {"Id": "2", "Message": "Second event"}
    transport = Transport({
        path: {"Members@odata.count": 2, "Members": [first],
               "Members@odata.nextLink": next_page},
        next_page: {"Members@odata.count": 2, "Members": [{"@odata.id": detail}]},
        detail: second,
    })
    assert entries(SimpleNamespace(redfish=transport), path, require_members=True) == [first, second]
    assert transport.requests == [path, next_page, detail]


def test_mixed_nvl_shelf_inventory_selects_direct_reads():
    from nodetools_runtime.core.inventory import Inventory
    inv = Inventory.from_file(str(ROOT / "tests/fixtures/mixed_powershelves.ini"))
    hosts = [host for host in inv.hosts.values() if host.role == "powershelf"]
    assert {h.get("oem") for h in hosts} == {"wistron", "smc", "lenovo"}
    for host in hosts:
        for command, cap in (("psfan", "fan"), ("pspsu", "psu")):
            options = context.Options(parse_args([command, host.name]))
            assert runtime.Runner(cap, options)._needs_profile(host) == (host.get("oem") != "wistron")


def test_liteon_component_direct_reads():
    for name in ("liteon-7rb", "liteon-9rb"):
        host = Host(name, "192.0.2.54", dict(platform="nvl", generation="gb300",
                    oem="liteon", role="powershelf", manager_id="bmc", chassis_id="powershelf"))
        for command, cap in (("psfan", "fan"), ("pspsu", "psu")):
            options = context.Options(parse_args([command, host.name]))
            assert not runtime.Runner(cap, options)._needs_profile(host)


@pytest.mark.parametrize("vendor,selected,expected", [
    ("hpe", None, True), ("hpe", "1", False), ("cisco", None, True),
    ("cisco", "DGX", False), ("aivres", None, True), ("kaytus", None, True)])
def test_hgx_profile_selection(vendor, selected, expected):
    host = Host("test", "192.0.2.1", dict(platform="hgx", generation="b300",
                oem=vendor, role="compute", system_id=selected), ["compute"])
    opts = context.Options(parse_args(["nodebios", "test"]))
    opts.action = None
    assert runtime.InfoRunner("bios", opts)._needs_profile(host) is expected


@pytest.mark.parametrize("platform", ["gb200", "gb300"])
@pytest.mark.parametrize("role", ["compute", "nvswitch", "powershelf"])
def test_nvl_short_form_is_generation_scoped(platform, role):
    device = model.Device(Host("unit", variables=dict(oem="wistron", platform=platform, role=role)))
    adapter = oem.for_device(device)
    if platform == "gb300":
        assert ".gb300." in type(adapter).__module__
    elif role != "compute":
        assert adapter is oem._DISCOVERED_INFRA
    else:
        assert ".gb300." not in type(adapter).__module__


def test_disabled_registration_never_falls_back(monkeypatch):
    from nodetools_runtime.errors import CapUnsupported
    device = model.Device(Host("unit", variables=dict(oem="dell", platform="hgx", role="compute",
                                                     system_model="PowerEdge XE9780")))
    monkeypatch.setitem(oem._HGX_READ_MODELS, ("dell", "POWEREDGE XE9780"), None)
    with pytest.raises(CapUnsupported):
        oem.for_device(device)
    device.vars.update(oem="smc", platform="gb300")
    monkeypatch.setitem(oem._PLATFORM_MODULES, ("nvl", "smc", "compute", "gb300"), None)
    with pytest.raises(CapUnsupported):
        oem.for_device(device)
    assert oem.for_device(model.Device(Host("unknown"))) is oem._GENERIC


@pytest.mark.parametrize("cap", ["fan", "psu"])
@pytest.mark.parametrize("case", ["zero", "missing", "invalid", "selected", "identity"])
def test_dgx_b300_layout(cap, case, monkeypatch):
    record = next(r for r in RECORDS if r["id"] == "dgx_b300_" + cap)
    runner, host, wire = prepare(record, monkeypatch)
    paths = record["direct_requests"]
    page = wire.data[paths[0]]
    items = page["Fans" if cap == "fan" else "Members"]
    if cap == "psu" and case in ("invalid", "missing"):
        wire.data.pop(paths[0].split("?")[0] + "?$expand=.")
    if case == "identity":
        host.vars.pop("gpu")
        host.vars.pop("generation", None)
        monkeypatch.setattr(runtime.scan, "load", lambda d: {"model": "DGXB300"})
    elif case == "selected":
        host.vars["chassis_id"] = "other"
    elif case == "missing":
        items.pop()
    elif case == "invalid":
        if cap == "fan":
            items[0]["ReadingUnits"] = "%"
        else:
            items[0]["Metrics"]["OutputPowerWatts"]["DataSourceUri"] = "/wrong"
    elif cap == "fan":
        items[0]["Reading"] = 0
    else:
        items[0]["Metrics"]["OutputPowerWatts"]["Reading"] = 0
    result = runner._one(host)
    if case == "selected":
        assert wire.requests and all("/DGX/" not in path for path in wire.requests)
    elif case in ("missing", "invalid"):
        assert result["error"]
        assert wire.requests[-1] == paths[0].split("?")[0]
    else:
        assert result["error"] is None
        assert wire.requests == paths
        if case == "zero":
            assert result["readings"][0]["value" if cap == "fan" else "output_watts"] == 0


@pytest.mark.parametrize("action", ["on", "off"])
def test_dgx_b300_power_transport(action):
    from unittest.mock import Mock
    host = Host("fixture", "192.0.2.1", dict(platform="hgx", oem="nvidia", gpu="b300"), ["compute"])
    device = model.Device(host)
    device.ipmi = Mock()
    device.ipmi.power.return_value = "Chassis Power Control: " + action
    adapter = oem.for_device(device)
    assert type(adapter).__name__ == "DgxB300"
    assert adapter.power(device, action) == ["fixture: Chassis Power Control: " + action]
    device.ipmi.power.assert_called_once_with(action)


def test_dgx_b300_unexpanded_supplies(monkeypatch):
    record = next(r for r in RECORDS if r["id"] == "dgx_b300_psu")
    runner, host, wire = prepare(record, monkeypatch)
    path = record["direct_requests"][0]
    base = path.split("?")[0]
    del wire.data[path]
    members = wire.data.pop(base + "?$expand=.")["Members"]
    wire.data[base] = {"@odata.id": base, "Members": [{"@odata.id": x["@odata.id"]} for x in members]}
    expected = [path, base + "?$expand=.", base]
    for row in members:
        uri = row["@odata.id"]
        wire.data[uri] = row
        expected.extend([uri, uri + "/Metrics"])
    expected.extend(record["direct_requests"][1:])
    result = runner._one(host)
    assert result["error"] is None and len(result["readings"]) == 12
    assert wire.requests == expected


def test_dgx_b300_discovered_manager_requires_unique_host_link(monkeypatch):
    from nodetools_runtime.subjects import management
    record = next(r for r in RECORDS if r["id"] == "dgx_b300_fan")
    _, host, wire = prepare(record, monkeypatch)
    host.vars.pop("generation")
    host.vars.pop("gpu")
    device = model.Device(host)
    device.redfish = wire
    managers = "/redfish/v1/Managers/"
    for key in ("BMC", "HGX_BMC_0"):
        wire.data[managers + key]["ManagerType"] = "BMC"
    assert management.bmc(device, "time")
    assert "/redfish/v1/Systems/DGX" in wire.requests
    wire.data["/redfish/v1/Systems/DGX"]["Links"]["ManagedBy"] = []
    from nodetools_runtime.errors import CapUnsupported
    with pytest.raises(CapUnsupported, match="unique host BMC"):
        management.bmc(device, "info")


def test_dgx_b300_disabled_media_is_read_only(monkeypatch):
    record = next(r for r in RECORDS if r["id"] == "dgx_b300_fan")
    _, host, wire = prepare(record, monkeypatch)
    device = model.Device(host)
    device.redfish = wire
    adapter = oem.for_device(device)
    assert adapter.vm(device, "status") == ["BMC_ID=BMC, RMediaStatus=Disabled, slots=0"]
    assert wire.requests == ["/redfish/v1/Managers/BMC", "/redfish/v1/Managers/BMC/VirtualMedia"]


@pytest.mark.parametrize("case", ["off", "on", "unknown", "missing", "wrong_name", "psu", "unit"])
def test_dgx_b300_powered_off_fans(case, monkeypatch):
    import gzip
    from nodetools_runtime.core.report import render

    record = next(r for r in RECORDS if r["id"] == "dgx_b300_fan")
    runner, host, wire = prepare(record, monkeypatch)
    fixture = ROOT / "docs/hardware/nvidia/hgx/dgx-b300/read-exceptions/fan-off.json.gz"
    with gzip.open(fixture) as stream:
        wire.data = json.load(stream)
    thermal, system = record["direct_requests"][0], "/redfish/v1/Systems/DGX"
    fans = wire.data[thermal]["Fans"]
    psu = next(x for x in fans if "PSU" in x["Name"])
    if case == "on":
        wire.data[system]["PowerState"] = "On"
    elif case == "unknown":
        del wire.data[system]
    elif case == "missing":
        fans.pop()
    elif case == "wrong_name":
        fans[0]["Name"] = "other"
    elif case == "psu":
        del psu["Reading"]
    elif case == "unit":
        psu["ReadingUnits"] = "%"
    result = runner._one(host)
    if case != "off":
        assert result["error"]
        return
    assert not result["error"] and wire.requests == [thermal, system]
    rows = result["readings"]
    assert len(rows) == 64
    assert [r["name"] for r in rows] == [x["Name"] for x in fans]
    assert sum(r.get("state") == "Absent" and not r["available"] for r in rows) == 40
    speeds = render([result], fan_speeds=True)[0].split(": ", 1)[1].split(",")
    assert speeds == [str(x.get("Reading", "NA")) for x in fans]
    assert sum(line.endswith(",NA,Absent") for line in render([result])) == 40


@pytest.mark.parametrize("case,expected", [
    ("missing", "Unknown"), ("wrong_slot", "Unknown"), ("disabled", "Unknown"),
    ("no_health", "Unknown"), ("unexpected", "Unknown"), ("bool", "Unknown"),
    ("critical", "Critical"), ("warning", "Warning"), ("native", "Critical"),
])
def test_dgx_b300_supply_health(case, expected, monkeypatch):
    record = next(r for r in RECORDS if r["id"] == "dgx_b300_psu")
    runner, host, wire = prepare(record, monkeypatch)
    paths = record["direct_requests"]
    status, power = paths[1:3]
    if case == "missing":
        del wire.data[status]
    elif case == "wrong_slot":
        wire.data[power]["Id"] = "PWR_PSU1"
    elif case == "disabled":
        wire.data[status]["Status"]["State"] = "Disabled"
    elif case == "no_health":
        del wire.data[power]["Status"]["Health"]
    elif case in ("unexpected", "bool"):
        wire.data[status]["Reading"] = True if case == "bool" else 3
    elif case == "native":
        wire.data[paths[0]]["Members"][0]["Status"] = {"Health": "Critical"}
    else:
        wire.data[power]["Status"]["Health"] = expected
    result = runner._one(host)
    assert not result["error"]
    rows = result["readings"]
    assert [row["health"] for row in rows] == [expected] + ["OK"] * 11
    assert rows[0]["output_watts"] == wire.data[paths[0]]["Members"][0]["Metrics"]["OutputPowerWatts"]["Reading"]
    assert wire.requests == (paths[:1] + paths[3:] if case == "native" else paths)


@pytest.mark.parametrize("case", ["unsupported", "link_only", "wrong_source"])
def test_dgx_b300_metrics_fallback(case, monkeypatch):
    record = next(r for r in RECORDS if r["id"] == "dgx_b300_psu")
    runner, host, wire = prepare(record, monkeypatch)
    path, *sensors = record["direct_requests"]
    shallow = path.split("?")[0] + "?$expand=."
    links = [x["Metrics"]["@odata.id"] for x in wire.data[shallow]["Members"]]
    metrics = wire.data[path]["Members"][0]["Metrics"]
    if case == "link_only":
        del metrics["OutputPowerWatts"]
        expected = [path, links[0], *sensors]
    else:
        if case == "unsupported":
            del wire.data[path]
        else:
            metrics["OutputPowerWatts"]["DataSourceUri"] = "/wrong"
        expected = [path, shallow, *links, *sensors]
    result = runner._one(host)
    assert not result["error"] and len(result["readings"]) == 12
    assert wire.requests == expected


@pytest.mark.parametrize("case", ["example", "identity", "explicit", "unknown", "selected", "zero", "missing", "duplicate",
                                  "absent", "invalid", "null", "unavailable"])
def test_dgx_b300_ambient_only(case, monkeypatch):
    from nodetools_runtime.core.inventory import Inventory
    record = next(r for r in RECORDS if r["id"] == "dgx_b300_inlet")
    runner, host, wire = prepare(record, monkeypatch)
    path = "/redfish/v1/Chassis/DGX/Thermal"
    requests = []
    if case == "example":
        host = Inventory.from_file(str(ROOT / "inventory.example.ini")).get("dgx-b300-01")
    if case in ("identity", "explicit", "unknown"):
        host.vars.pop("gpu")
        host.vars.pop("generation", None)
        requests.append("/redfish/v1/Systems/DGX")
    if case == "explicit":
        host.vars["chassis_id"] = "DGX"
    if case == "unknown":
        del wire.data[requests[0]]
        assert runner._one(host)["error"]
        assert wire.requests == requests
        return
    if case == "selected":
        host.vars["chassis_id"] = "other"
        path = "/redfish/v1/Chassis/other/Thermal"
    requests.append(path)
    page = wire.data.get(path)
    if page:
        items = page["Temperatures"]
        ambient = next(t for t in items if t["Name"] == "TEMP_AMBIENT")
        items.insert(0, {"Name": "TEMP_GB1_INLET2", "ReadingCelsius": 59})
        ambient["MemberId"] = "999"
        if case == "zero":
            ambient["ReadingCelsius"] = 0
        elif case == "missing":
            items.remove(ambient)
        elif case == "duplicate":
            items.append(ambient.copy())
        elif case == "absent":
            ambient["Status"]["State"] = "Absent"
        elif case == "invalid":
            ambient["ReadingCelsius"] = True
        elif case == "null":
            ambient["ReadingCelsius"] = None
        elif case == "unavailable":
            del wire.data[path]
    result = runner._one(host)
    assert wire.requests == requests
    if case in ("example", "identity", "explicit", "zero"):
        assert result["error"] is None
        assert [(r["id"], r["value"]) for r in result["readings"]] == [
            ("TEMP_AMBIENT", 0 if case == "zero" else 34)]
    else:
        assert result["error"] and not result.get("readings")
