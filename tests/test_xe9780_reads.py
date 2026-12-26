from inventory_fixtures import DEFAULTS
from nodetools_runtime.oem.vendors.dell.hgx import racadm
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime.commands import context
from nodetools_runtime import cli
from nodetools_runtime.core import runtime, scan
from nodetools_runtime.audit import redfish_snapshot
from nodetools_runtime.commands.arguments import parse_args
from nodetools_runtime.errors import TransportError
from nodetools_runtime.core.inventory import Host
from nodetools_runtime.oem.vendors.dell.hgx.models import xe9780 as dell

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
    opts = context.Options(parse_args([record["command"], "snapshot"]))
    opts.action = None
    runner = runtime.InfoRunner if record["capability"] in {"macs", "bios", "vm", "bootorder", "netboot"} else runtime.Runner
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
        assert len(set(rows)) == record["expected_rows"]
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
    runner, host, t = replay(CASES[0], monkeypatch)
    identity = scan.read_identity(t)
    assert len(t.requests) == 3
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


def test_policy_replay(monkeypatch):
    from nodetools_runtime.oem.vendors.dell.hgx import power_policy as p
    record = next(r for r in CASES if r["capability"] == "psu")
    runner, host, transport = replay(record, monkeypatch)
    runner.options.psu_mode = True
    result = runner._one(host)
    assert not result["error"]
    assert [r["value"] for r in result["readings"]] == ["A/B Grid Redundant", "OK", "Enabled"]
    assert transport.requests == [(p.ATTR, 200), (p.POWER, 200)]


@pytest.fixture
def policy_device():
    import gzip
    record = CASES[0]
    with gzip.open(DIR / record["fixture"]) as f:
        data = {k: v["body"] for k, v in json.load(f)["resources"].items()}
    d = SimpleNamespace(vars={}, name="node", redfish=Mock())
    data[dell.power_policy.REGISTRY] = json.loads((Path(__file__).parent / "fixtures/xe9780-psu-registry.json").read_text())
    # The archived registry omits these Value lists. Supplement the mock only
    # with the XE9780 enumerations read from a live HPC-profile registry.
    choices = {
        "LogicalProc": ["Enabled", "Disabled"],
        "CpuPaLimit": ["Enabled", "Disabled"],
        "MadtCoreEnumeration": ["Linear", "RoundRobin"],
        "ProcCores": ["All", "25", "50", "75"],
    }
    for field in data[dell.BIOS + "/BiosRegistry"]["RegistryEntries"]["Attributes"]:
        key = field["AttributeName"]
        if key in choices and not field.get("Value"):
            field["Value"] = [{"ValueName": v} for v in choices[key]]
    # Supplement the incomplete archived BIOS registry for preset tests.
    attrs = data[dell.BIOS]["Attributes"]
    attrs["CpuPaLimit"] = "Disabled"
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    for name in sorted(b.OPTIONAL_ATTRIBUTES - {"LatencyOptimizedMode", "EnergyPerformanceBias"}):
        value = b.OPT_INTEL[name]
        attrs[name] = value
        rows = data[b.BIOS + "/BiosRegistry"]["RegistryEntries"]["Attributes"]
        if not any(row["AttributeName"] == name for row in rows):
            rows.append(dict(AttributeName=name, Hidden=False, ReadOnly=False, Type="Enumeration",
                             Value=[dict(ValueName=value)]))
    fields = data[dell.BIOS + "/BiosRegistry"]["RegistryEntries"]["Attributes"]
    for key in ["ErrPrompt"] + [f"{k}Dev{i}EnDis" for k in ("Pxe", "Http") for i in range(1, 5)]:
        attrs[key] = "Disabled" if key == "ErrPrompt" else "Enabled"
        fields.append(dict(AttributeName=key, Type="Enumeration", Hidden=False, ReadOnly=False,
                           Value=[dict(ValueName=v) for v in ("Enabled", "Disabled")]))
    # Reproduce the Custom profile dependency from the live XE9780 registry.
    registry = data[dell.BIOS + "/BiosRegistry"]["RegistryEntries"]
    for key in ("ProcC1E", "ProcCStates"):
        registry.setdefault("Dependencies", []).append({"Dependency": {
            "MapFrom": [{"MapFromAttribute": "SysProfile", "MapFromProperty": "CurrentValue",
                         "MapFromCondition": "NEQ", "MapFromValue": "Custom"}],
            "MapToAttribute": key, "MapToProperty": "ReadOnly", "MapToValue": True}})
    attrs["NumberOfPxeDevices"] = 4
    fields.append(dict(AttributeName="NumberOfPxeDevices", Type="Integer", Hidden=False,
                       ReadOnly=False, LowerBound=1, UpperBound=4))
    d.redfish.get.side_effect = data.get

    def write(path, body):
        data[path]["Attributes"].update(body["Attributes"])
        return 200, {}
    d.redfish.patch.side_effect = write
    return d


@pytest.mark.parametrize("action", ["max", "nm", "failover"])
def test_policy_actions(policy_device, action):
    from nodetools_runtime.oem.vendors.dell.hgx import power_policy as p
    d = policy_device
    assert "preview" in p.control(d, action, False)
    d.redfish.patch.assert_not_called()
    p.control(d, action, True)
    if action == "failover":
        d.redfish.patch.assert_not_called()
    else:
        d.redfish.patch.assert_called_once_with(p.ATTR, {"Attributes": {p.KEY: p.MODES[action]}})
    assert p.policy(d) == p.MODES[action]


def test_policy_missing_member(policy_device):
    from nodetools_runtime.oem.vendors.dell.hgx import power_policy as p
    policy_device.redfish.get(p.POWER)["PowerSupplyRedundancy"][0]["RedundancyGroup"].pop()
    with pytest.raises(TransportError):
        p.read(policy_device)


def test_dell_profile_variation_keeps_processor_settings(policy_device):
    d = policy_device
    fields = d.redfish.get(dell.BIOS + "/BiosRegistry")["RegistryEntries"]["Attributes"]
    epb = next(row for row in fields if row["AttributeName"] == "EnergyPerformanceBias")
    epb["Hidden"] = True
    attrs = d.redfish.get(dell.BIOS)["Attributes"]
    for key in ("ExtraProfile", "WriteOnlySetting"):
        attrs[key] = "Value"
        fields.append(dict(epb, Hidden=False, AttributeName=key, WriteOnly=key == "WriteOnlySetting"))
    rows = dell.XE9780().bios(d, None)
    assert any("ExtraProfile=Value" in row for row in rows)
    assert any("MadtCoreEnumeration=Linear" in row for row in rows)
    assert not any("EnergyPerformanceBias=" in row or "WriteOnlySetting=" in row for row in rows)


@pytest.mark.parametrize("base", [True, False])
def test_dell_linear_enumeration(policy_device, base):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    d = policy_device
    attrs = d.redfish.get(b.BIOS)["Attributes"]
    attrs.update(b.OPT_INTEL, MadtCoreEnumeration="RoundRobin")
    d.redfish.get(b.BIOS + "/Settings")["Attributes"].clear()
    preview = b.apply(d, base=base, dry_run=True)
    assert "node: MadtCoreEnumeration current=RoundRobin pending=None target=Linear change" in preview
    d.redfish.patch.assert_not_called()
    b.apply(d, base=base)
    d.redfish.patch.assert_called_once_with(b.BIOS + "/Settings", {"Attributes": {"MadtCoreEnumeration": "Linear"}})


def test_bios_groups(policy_device):
    rows = dell.XE9780().bios(policy_device, None)
    assert policy_device.redfish.get.call_count == 2
    for group, key in (("SysProfileSettings", "SysProfile"), ("ProcSettings", "SubNumaCluster"),
                       ("MemSettings", "NodeInterleave"), ("BootSettings", "BootMode")):
        assert any(row.endswith(f"#{group}]") for row in rows)
        assert any(f"{key}=" in row for row in rows)
    assert not any("SetBootOrder" in row and row.endswith("=") for row in rows)


def test_missing_logical_proc_values_refuse_write(policy_device):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    from nodetools_runtime.errors import CapUnsupported
    d = policy_device
    fields = d.redfish.get(b.BIOS + "/BiosRegistry")["RegistryEntries"]["Attributes"]
    next(row for row in fields if row["AttributeName"] == "LogicalProc")["Value"] = []
    with pytest.raises(CapUnsupported, match="LogicalProc"):
        b.apply(d)
    d.redfish.patch.assert_not_called()


def test_dell_preset(policy_device):
    from nodetools_runtime.oem.vendors.dell.hgx import bios
    d = policy_device
    assert "preview" in bios.apply(d, dry_run=True)[-1]
    d.redfish.patch.assert_not_called()
    bios.apply(d, base=True)
    path = bios.BIOS + "/Settings"
    d.redfish.patch.assert_called_once_with(path, {"Attributes": {
        "LogicalProc": "Enabled", "SubNumaCluster": "Disabled",
    }})
    bios.apply(d)
    d.redfish.patch.assert_called_with(path, {"Attributes": {
        "WorkloadProfile": "NotConfigured", "SysProfile": "Custom", "ProcPwrPerf": "OsDbpm",
        "ProcC1E": "Enabled", "ProcCStates": "Enabled",
        "LatencyOptimizedMode": "Enabled",
    }})
    assert d.redfish.patch.call_count == 2


@pytest.mark.parametrize("problem", ["missing", "locked", "hidden", "enum"])
def test_dell_optional_latency(policy_device, problem):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    d = policy_device
    fields = d.redfish.get(b.BIOS + "/BiosRegistry")["RegistryEntries"]["Attributes"]
    row = next(r for r in fields if r["AttributeName"] == "LatencyOptimizedMode")
    if problem == "missing":
        fields.remove(row)
    elif problem == "enum":
        row["Value"] = []
    else:
        row["ReadOnly" if problem == "locked" else "Hidden"] = True
    assert any("LatencyOptimizedMode" in line and "skipped" in line for line in b.apply(d))
    d.redfish.patch.assert_called_once_with(b.BIOS + "/Settings", {"Attributes": {
        "WorkloadProfile": "NotConfigured", "LogicalProc": "Enabled", "SubNumaCluster": "Disabled",
        "SysProfile": "Custom", "ProcPwrPerf": "OsDbpm",
        "ProcC1E": "Enabled", "ProcCStates": "Enabled",
    }})


@pytest.mark.parametrize("base", [True, False])
def test_dell_standalone_preset(policy_device, base):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    d = policy_device
    current = d.redfish.get(b.BIOS)["Attributes"]
    current.update(b.OPT_INTEL, ProcVirtualization="Enabled", SysProfile="PerfOptimized",
                   LatencyOptimizedMode="Disabled")
    expected = {"ProcVirtualization": "Disabled"}
    if not base:
        expected.update(SysProfile="Custom", LatencyOptimizedMode="Enabled")
    b.apply(d, base=base)
    assert "Already staged" in b.apply(d, base=base)[-1]
    d.redfish.patch.assert_called_once_with(b.BIOS + "/Settings", {"Attributes": expected})
    current.update(expected)
    d.redfish.get(b.BIOS + "/Settings")["Attributes"].clear()
    result = b.apply(d, base=base)
    assert "no changes required" in result[-1]
    assert "SST skipped" not in " ".join(result)
    assert d.redfish.patch.call_count == 1
    d.redfish.post.assert_not_called()


@pytest.mark.parametrize("key", ["LogicalProc", "SysProfile"])
def test_dell_locked_target_blocks_entire_preset(policy_device, key):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    from nodetools_runtime.errors import CapUnsupported
    d = policy_device
    d.redfish.get(b.BIOS)["Attributes"]["SysProfile"] = "PerfOptimized"
    fields = d.redfish.get(b.BIOS + "/BiosRegistry")["RegistryEntries"]["Attributes"]
    next(row for row in fields if row["AttributeName"] == key)["ReadOnly"] = True
    with pytest.raises(CapUnsupported, match=key):
        b.apply(d)
    d.redfish.patch.assert_not_called()


def test_bf3_status_does_not_stage(policy_device, monkeypatch):
    from nodetools_runtime.oem.vendors.dell.hgx import diagnostics
    from nodetools_runtime.subjects import bios
    d = policy_device
    d.odm = dell.XE9780()
    d.options = SimpleNamespace(action="bf3-status")
    d.address = "192.0.2.1"
    d.cred = Mock(return_value="example")
    assert len(bios.collect(d, "bf3-status", d.options)) == 2
    assert len(d.odm.netboot(d, "pxe")) == 4
    get = d.redfish.get.side_effect
    d.redfish.get.side_effect = lambda path: {} if "/DellNetworkAttributes/" in path else get(path)
    client = Mock()
    monkeypatch.setattr(racadm, "Racadm", lambda *a: client)
    group = "NIC.BlueFieldInternalCpuConfiguration"
    client.run.side_effect = [f"{group}.1 [Key=NIC.Slot.6-1-1#BlueFieldInternalCpuConfiguration]",
                              "InternalCpuOffloadEngine=Disabled"]
    assert runtime.is_info_read("bios", d.options)
    assert not runtime.is_info_read("bios", SimpleNamespace(action="bf3"))
    assert "configured=NIC" in bios.collect(d, "bf3-status", d.options)[0]
    assert [c.args for c in client.run.call_args_list] == [
        ("get", group), ("get", group + ".1.InternalCpuOffloadEngine")]
    d.redfish.patch.assert_not_called()


def test_monitor_policy_extra_requests(monkeypatch):
    from nodetools_runtime.oem.vendors.dell.hgx import power_policy as p
    record = next(r for r in CASES if r["capability"] == "monitor")
    runner, host, t = replay(record, monkeypatch)
    runner.options.psu_mode = True
    result = runner._one(host)
    assert not result["error"]
    assert [path for path, status in t.requests] == record["direct_requests"] + [p.ATTR, p.POWER]
    assert [row["value"] for row in result["readings"][-3:]] == ["A/B Grid Redundant", "OK", "Enabled"]


def test_policy_guard(policy_device):
    from nodetools_runtime.oem.vendors.dell.hgx import power_policy as p
    from nodetools_runtime.errors import CapUnsupported
    d = policy_device
    d.vars["manager_id"] = "HGX_BMC_0"
    with pytest.raises(CapUnsupported):
        p.control(d, "max", True)
    d.vars.clear()
    d.redfish.get(p.REGISTRY)["RegistryEntries"]["Attributes"][0]["Readonly"] = True
    with pytest.raises(CapUnsupported):
        p.control(d, "max", True)
    d.redfish.patch.assert_not_called()


def test_sensor_trace(policy_device):
    d = policy_device
    path = dell.BASE + "Sensors?$expand=*($levels=1)"
    data = d.redfish.get(path)
    assert len(dell.XE9780.diagnostic_read(d, "trace")) == 127
    data["Members"][0]["Reading"] = 0
    assert dell.XE9780.diagnostic_read(d, "trace")[0].split()[1] == "0"
    data["Members"].pop()
    with pytest.raises(TransportError):
        dell.XE9780.diagnostic_read(d, "trace")


@pytest.mark.parametrize("value", ["00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF", None])
def test_inventory_preserves_reported_ethernet_address(monkeypatch, value):
    runner, host, t = replay(next(r for r in CASES if r["capability"] == "macs"), monkeypatch)
    t.records[dell.MACS]["body"]["Members"][0]["MACAddress"] = value
    result = runner._one(host)
    assert result["error"] is None and len(result["lines"]) == 4
    assert result["lines"][0].split(",")[1] == ("null" if value is None else value)


def test_incomplete_ethernet_collection_is_not_success(monkeypatch):
    runner, host, t = replay(next(r for r in CASES if r["capability"] == "macs"), monkeypatch)
    t.records[dell.MACS]["body"]["Members"].pop()
    result = runner._one(host)
    assert result["error"] and not result["lines"]


def test_dell_sel_paging():
    from nodetools_runtime.oem.vendors.dell.hgx import Dell, _SEL
    path = _SEL + "/Entries"
    pages = {path: {"Members": [{"Id": "1", "Message": "first"}],
                    "Members@odata.count": 2, "Members@odata.nextLink": path + "?$skip=1"},
             path + "?$skip=1": {"Members": [{"Id": "2", "Message": "second"}]}}
    d = SimpleNamespace(name="node", redfish=Mock())
    d.redfish.get.side_effect = pages.get
    assert Dell().eventlog(d, None) == ["node: NA NA first [SEL 1]", "node: NA NA second [SEL 2]"]
    pages[path]["Members@odata.count"] = 3
    with pytest.raises(TransportError, match="incomplete"):
        Dell().eventlog(d, None)


@pytest.mark.parametrize("outcome", ["lost", "slow", "failed", "conflict", "budget", "unsafe"])
def test_write_confirmation(monkeypatch, outcome):
    from nodetools_runtime.subjects.common import patch_and_confirm
    rf, check = Mock(), Mock(side_effect=[False, True])
    d = SimpleNamespace(redfish=rf)
    waits = []
    monkeypatch.setattr("time.sleep", waits.append)
    rf.remaining_seconds.return_value = 2 if outcome == "budget" else 180
    rf.patch_location = "/redfish/v1/TaskService/Tasks/123"
    rf.patch.return_value = 202, {}
    rf.get_raw.side_effect = [(200, {"TaskState": "Running"}),
                              (200, {"TaskState": "Completed"})]
    if outcome == "lost":
        rf.patch.side_effect = TransportError("connection lost")
    elif outcome == "failed":
        rf.get_raw.side_effect = [(200, {"TaskState": "Exception"})]
    elif outcome == "conflict":
        rf.patch.return_value = 412, {}
    elif outcome == "unsafe":
        rf.patch_location = "https://example.invalid/tasks/1"

    def submit():
        patch_and_confirm(d, "/settings", {"flag": True}, check, inspect_command="status")

    if outcome in ("slow", "lost"):
        submit()
        assert check.call_count == 2
        assert waits == [5] * (2 if outcome == "slow" else 1)
    else:
        with pytest.raises(TransportError):
            submit()
        assert not waits and not check.called
    assert rf.patch.call_count == 1


def test_dual_host_status(monkeypatch):
    from nodetools_runtime.subjects import power, firmware
    from nodetools_runtime.errors import CapUnsupported
    rows = {"/redfish/v1/Systems/HGX_Baseboard_0": {"PowerState": "On"},
            "/redfish/v1/Systems/System.Embedded.1": {"Model": "PowerEdge XE9780", "PowerState": "Off"}}
    monkeypatch.setattr(firmware, "collection", lambda *a, **kw: rows.items())
    assert power._redfish_power_source(None, None)["PowerState"] == "Off"
    rows["/redfish/v1/Systems/other"] = {"PowerState": "On"}
    with pytest.raises(CapUnsupported):
        power._redfish_power_source(None, None)


@pytest.mark.parametrize("linked_slot", ["9", "6", "swapped", None])
def test_network_card_moved(monkeypatch, linked_slot):
    from nodetools_runtime.subjects import netboot
    runner, host, t = replay(next(r for r in CASES if r["capability"] == "macs"), monkeypatch)
    t.records = json.loads(json.dumps(t.records).replace("NIC.Slot.6", "NIC.Slot.9"))
    result = runner._one(host)
    assert not result["error"] and len(result["lines"]) == 4
    assert sum("NIC.Slot.9-" in row for row in result["lines"]) == 2
    assert t.requests == [(dell.MACS, 200), (dell.ADAPTERS, 200)]
    items = t.records[dell.SYSTEM + "/BootOptions?$expand=."]["body"]["Members"]
    for item in items:
        item.pop("RelatedItem", None)
    if linked_slot:
        adapter = "NIC.Slot." + ("9" if linked_slot == "swapped" else linked_slot)
        for item in items:
            if not item["DisplayName"].startswith("PXE"):
                continue
            port = int(item["DisplayName"].split(" Port ")[1].split()[0])
            if linked_slot == "swapped":
                port = 3 - port
            item["RelatedItem"] = [{"@odata.id": dell.BASE + f"NetworkAdapters/{adapter}/"
                                    f"NetworkDeviceFunctions/{adapter}-{port}-1"}]
    d = SimpleNamespace(odm=dell.XE9780(), redfish=t, vars=host.vars, name=host.name,
                        role="compute", identity={}, profile=None)
    rows = netboot.collect(d, "list", SimpleNamespace(netboot_filters={"slot": "9"}))
    assert len(rows) == 2 and all("slot=9 " in row for row in rows)
    assert any("NIC.Slot.1/Ports" in path for path, _ in t.requests) == (linked_slot != "9")


@pytest.mark.parametrize("vendor,expected", [("Dell", 1), ("Other", 0)])
def test_discovery_member_scope(vendor, expected):
    managers = ["/redfish/v1/Managers/" + name for name in ("HGX_BMC_0", "iDRAC.Embedded.1")]
    systems = ["/redfish/v1/Systems/" + name for name in ("HGX_Baseboard_0", "System.Embedded.1")]
    root = "/redfish/v1"
    data = {root: {"Vendor": vendor}}
    for kind, paths in (("Managers", managers), ("Systems", systems)):
        data[root + "/" + kind] = {"Members": [{"@odata.id": path} for path in paths]}
    rf = Mock()
    rf.get.side_effect = data.get
    scan.read_identity(rf, {"chassis_id": "selected"})
    assert rf.get.call_args_list[2].args[0] == managers[expected]
    assert rf.get.call_args_list[-1].args[0] == root + "/Chassis/selected"
    rf.reset_mock()
    scan.read_identity(rf, {"manager_id": "HGX_BMC_0"})
    assert [c.args[0] for c in rf.get.call_args_list] == [
        root, managers[0], root + "/Systems", systems[expected]]
    data[root + "/Systems"]["Members"].append({"@odata.id": root + "/Systems/System_0"})
    scan.read_identity(rf, {"manager_id": "HGX_BMC_0"})
    assert rf.get.call_args.args[0] == root + "/Systems/System_0"


def test_firmware_discovery_preserves_device(monkeypatch):
    from nodetools_runtime.core import model
    from nodetools_runtime.subjects import firmware
    d = model.Device(Host("test", "192.0.2.1", {}, ["compute"]))
    d.redfish = Mock()
    d.redfish.get.return_value = {"Id": "Root"}
    d.identity = {"model": "original"}
    def members(device, path):
        if path.endswith("/Systems"):
            yield path + "/1", {"Manufacturer": "Other", "Model": "example", "BiosVersion": "1"}
    monkeypatch.setattr(firmware, "collection", members)
    assert list(firmware.inventory(d)) == ["example BIOS  1"]
    assert d.identity == {"model": "original"} and d.odm is None


def test_policy_cli(policy_device, tmp_path, monkeypatch, capsys):
    inv = tmp_path / "inventory.ini"
    inv.write_text(DEFAULTS + "[compute]\nx1 host=192.0.2.1\nx2 host=192.0.2.2\n")
    d = policy_device
    d.close = Mock()
    monkeypatch.setattr(runtime.Runner, "_device", lambda self, host: d)
    adapter = dell.XE9780()
    monkeypatch.setattr(runtime.oem, "for_device", lambda *a, **kw: adapter)

    def run(*args, node="x1"):
        return cli.main(["nodepsu", "-i", str(inv), node, *args])

    assert run("policy") == 0
    assert "PSU_MODE=A/B Grid Redundant" in capsys.readouterr().out
    assert run("policy", "--help") == 0
    assert "Not Redundant" in capsys.readouterr().out
    assert run("policy", "nm", "--dry-run") == 0
    assert "preview" in capsys.readouterr().out
    for old in ("mode", "rs", "max", "nm", "failover"):
        assert run(old) != 0
    with pytest.raises(SystemExit):
        run("policy", "max", "--apply")
    assert run("policy", "unknown") != 0
    assert run("policy", "max", node="x[1-2]") != 0
    d.redfish.patch.assert_not_called()
    assert run("policy", "nm") == 0
    p = dell.power_policy
    d.redfish.patch.assert_called_once_with(p.ATTR, {"Attributes": {p.KEY: p.MODES["nm"]}})
    d.redfish.reset_mock()
    adapter = SimpleNamespace()
    for args in ((), ("--help",), ("max",)):
        assert run("policy", *args) != 0
        output = capsys.readouterr()
        assert "PSU policy unavailable" in output.out + output.err
    d.redfish.patch.assert_not_called()


def test_bios_preview_cli(policy_device, tmp_path, monkeypatch, capsys):
    inv = tmp_path / "inventory.ini"
    inv.write_text(DEFAULTS + "[compute]\nx host=192.0.2.1\n")
    d = policy_device
    d.close = Mock()
    d.redfish.read_error = None
    adapter = dell.XE9780()
    monkeypatch.setattr(runtime.InfoRunner, "_device", lambda self, host: d)
    monkeypatch.setattr(runtime.oem, "for_device", lambda *a, **kw: adapter)
    for action in ("base", "opt"):
        assert cli.main(["nodebios", "-i", str(inv), "x", action, "--dry-run"]) == 0
        out = capsys.readouterr().out
        assert "preview only" in out and "SubNumaCluster" in out
        for key in ("SysProfile", "ProcCStates", "LatencyOptimizedMode", "MemFrequency", "ProcPwrPerf"):
            assert (key in out) == (action == "opt")
    adapter = SimpleNamespace(bios=Mock())
    assert cli.main(["nodebios", "-i", str(inv), "x", "base", "--dry-run"]) == 1
    assert "--dry-run requires nodebios NODE opt" in capsys.readouterr().out
    adapter.bios.assert_not_called()
    d.redfish.patch.assert_not_called()
    d.redfish.post.assert_not_called()


def test_xe9780_pxe_preview(monkeypatch):
    from nodetools_runtime.errors import CapUnsupported
    from nodetools_runtime.subjects import netboot
    _, host, rf = replay(CASES[0], monkeypatch)
    opts = SimpleNamespace(netboot_dry_run=True)
    d = SimpleNamespace(odm=dell.XE9780(), redfish=rf, vars=host.vars, name=host.name,
                        role="compute", identity={}, profile=None, options=opts)
    for port, order in [(1, "Boot0004 -> Boot0001 -> Boot0000"), (2, "Boot0000 -> Boot0001 -> Boot0004")]:
        opts.netboot_filters = {"slot": "6", "port": f"nic.slot.6-{port}"}
        rows = netboot.collect(d, "prefer", opts)
        assert isinstance(rows, list) and rows[2].endswith(order)
    opts.netboot_filters = {"slot": "6"}
    assert netboot.collect(d, "prefer", opts)[2].endswith("Boot0004 -> Boot0000 -> Boot0001")
    opts.netboot_dry_run = False
    opts.netboot_count = 2
    with pytest.raises(CapUnsupported, match="one node"):
        netboot.collect(d, "prefer", opts)
    opts.netboot_dry_run = True
    rf.records[dell.SYSTEM + "/Settings"]["body"]["Boot"]["BootOrder"].reverse()
    with pytest.raises(CapUnsupported, match="conflicting"):
        netboot.collect(d, "prefer", opts)


@pytest.fixture
def activation_device(policy_device, monkeypatch):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a
    d = policy_device
    d.odm = dell.XE9780()
    d.role = "compute"
    d.address = "192.0.2.1"
    d.cred = Mock(return_value="fixture")
    d.options = SimpleNamespace(netboot_count=1, netboot_filters={"slot": "6"},
                                bios_dry_run=False, boot_order=None)
    data = d.redfish.get.side_effect.__self__
    data[a.JOBS + "?$expand=*($levels=1)"] = {
        "@odata.id": a.JOBS, "Members": [], "Members@odata.count": 0}
    d.redfish.url.side_effect = lambda p: p
    d.redfish._etags = {a.SETTINGS: '"test"'}
    rac = Mock()
    rac.run.return_value = "Job created: JID_123"
    monkeypatch.setattr(racadm, "Racadm", Mock(return_value=rac))
    monkeypatch.setattr(a.time, "sleep", lambda _: None)
    jid = a.JOBS + "/JID_123"
    data[jid] = {"@odata.id": jid, "Name": a.CONFIG, "Id": "JID_123", "JobState": "Starting", "JobStatus": "OK",
                 "Oem": {"Dell": {"OemJobState": "Scheduled"}}}
    return d, data, rac


def test_dual_pxe_stage_and_schedule(activation_device):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a
    from nodetools_runtime.subjects import netboot, bios
    from nodetools_runtime.errors import CapUnsupported
    d, data, rac = activation_device
    order = ["Boot0004", "Boot0000", "Boot0001"]
    plan = netboot.collect(d, "prefer", d.options)
    d.redfish.patch.return_value = (200, {})
    d.redfish.patch.side_effect = None
    with pytest.raises(TransportError, match="readback"):
        netboot.apply(d, plan)
    d.redfish.patch.assert_called_once_with(a.SETTINGS, {
        "Boot": {"BootOrder": order}, "@Redfish.SettingsApplyTime": {"ApplyTime": "Deferred"}},
        etag_source=a.SETTINGS)

    def patch(path, body, **kw):
        data[path]["Boot"].update(body["Boot"])
        return 200, {}

    d.redfish.patch.side_effect = patch
    netboot.apply(d, plan)
    netboot.apply(d, netboot.collect(d, "prefer", d.options))
    assert d.redfish.patch.call_count == 2
    data[a.BIOS + "/Settings"]["Attributes"] = {"SubNumaCluster": "Disabled"}
    with pytest.raises(CapUnsupported, match="boot order"):
        bios.collect(d, "apply", d.options)
    d.options.bios_dry_run = True
    assert "Preview" in bios.collect(d, "apply", d.options)[-1]
    rac.run.assert_not_called()
    d.options.bios_dry_run = False
    d.options.boot_order = ",".join(order)
    assert "JID_123 Scheduled" in bios.collect(d, "apply", d.options)[-2]
    rac.run.assert_called_once_with("jobqueue", "create", "BIOS.Setup.1-1", "-s", "TIME_NOW")
    d.redfish.post.assert_not_called()


@pytest.mark.parametrize("case", ["busy", "partial", "override", "etag", "foreign", "changed"])
def test_activation_guards(activation_device, case):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a
    from nodetools_runtime.errors import CapUnsupported
    from nodetools_runtime.subjects import netboot
    d, data, rac = activation_device
    q = data[a.JOBS + "?$expand=*($levels=1)"]
    plan = netboot.collect(d, "prefer", d.options)
    if case == "busy":
        q["Members"] = [data[a.JOBS + "/JID_123"]]
        q["Members@odata.count"] = 1
        assert "Scheduled" in a.job(d, "jobs", d.options)[0]
    elif case == "partial":
        q["Members@odata.nextLink"] = "more"
    elif case == "override":
        data[a.SYSTEM]["Boot"]["BootSourceOverrideEnabled"] = "Once"
    elif case == "etag":
        d.redfish._etags.clear()
    elif case == "foreign":
        data[a.BIOS + "/Settings"]["Attributes"] = {"Other": "Enabled"}
    else:
        data[a.SETTINGS]["Boot"]["BootOrder"].reverse()
    with pytest.raises((TransportError, CapUnsupported)):
        netboot.apply(d, plan)
    if case != "etag":
        with pytest.raises((TransportError, CapUnsupported)):
            a.job(d, "apply", d.options)
    d.redfish.patch.assert_not_called()
    rac.run.assert_not_called()


def test_bootorder_fallback_and_override(policy_device):
    from nodetools_runtime.errors import CapUnsupported
    d = policy_device
    d.redfish.get.side_effect(dell.SYSTEM + "/BootOptions?$expand=.")["Members"].pop()
    assert len(dell.XE9780().bootorder(d, None)) == 3
    d.vars["system_id"] = "HGX_Baseboard_0"
    with pytest.raises(CapUnsupported):
        dell.XE9780().bootorder(d, None)


def test_activation_noop_and_failures(activation_device):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a
    from nodetools_runtime.subjects import bios
    from nodetools_runtime.errors import CapUnsupported
    d, data, rac = activation_device
    assert "No pending" in bios.collect(d, "apply", d.options)[0]
    rac.run.assert_not_called()
    data[a.BIOS + "/Settings"]["Attributes"] = {"SubNumaCluster": "Disabled"}
    data[a.JOBS + "/JID_123"]["JobState"] = "Exception"
    with pytest.raises(TransportError, match="unconfirmed"):
        bios.collect(d, "apply", d.options)
    rac.run.return_value = "no ID"
    with pytest.raises(TransportError, match="uncertain"):
        bios.collect(d, "apply", d.options)
    d.odm = SimpleNamespace()
    with pytest.raises(CapUnsupported):
        bios.collect(d, "apply", d.options)
    assert rac.run.call_count == 2


def test_apply_cli_guards(tmp_path, monkeypatch, capsys):
    inv = tmp_path / "hosts.ini"
    inv.write_text(DEFAULTS + "[compute]\nx1 host=192.0.2.1\nx2 host=192.0.2.1\n")
    monkeypatch.setattr(runtime, "build_device", lambda *a, **kw: pytest.fail("unexpected device access"))
    assert cli.main(["nodebios", "-i", str(inv), "x[1-2]", "apply"]) == 1
    assert capsys.readouterr().out.count("duplicate BMC address") == 2
    assert cli.main(["nodebios", "-i", str(inv), "x1", "jobs", "--boot-order", "Boot0000"]) == 1
    assert "--boot-order requires" in capsys.readouterr().err


def test_bios_registry_fallback_and_selection(policy_device, monkeypatch):
    from nodetools_runtime.errors import CapUnsupported
    d = policy_device
    adapter = dell.XE9780()
    d.redfish.get.side_effect(dell.BIOS + "/BiosRegistry")["Id"] = "other"
    fallback = Mock(return_value=["fallback"])
    monkeypatch.setattr(dell.Dell, "_profile_settings", fallback)
    assert adapter.bios(d, None) == ["fallback"]
    d.vars["system_id"] = "other"
    with pytest.raises(CapUnsupported):
        adapter.bios(d, None)
    fallback.assert_called_once()


@pytest.mark.parametrize("size", [1, 2])
@pytest.mark.parametrize("record", [r for r in CASES if "replay_without_model" in r],
                         ids=lambda r: r["id"])
def test_dell_hgx_basic_inventory(record, size, monkeypatch):
    from nodetools_runtime.core import model
    from nodetools_runtime import oem
    from nodetools_runtime.core.inventory import Inventory

    runner, _, _ = replay(record, monkeypatch)
    hosts = list(Inventory.from_text(DEFAULTS + "[rack]\n" + "".join(
        f"unit{i} host=192.0.2.{i}\n" for i in range(1, size + 1))).hosts.values())
    adapter = type(oem.for_device(model.Device(hosts[0])))
    assert adapter.__module__ + "." + adapter.__name__ == record["replay_without_model"]
    snapshot = redfish_snapshot.load(DIR / record["fixture"])
    transports = {h.address: redfish_snapshot.Replay(snapshot) for h in hosts}
    monkeypatch.setattr(runtime, "Redfish", lambda address, *a, **kw: transports[address])
    runner.options.jobs = size
    results = runner.run(hosts)
    assert len(results) == size
    for result in results:
        assert not result["error"], result
        assert len(result["lines"]) == record["expected_rows"]
    for transport in transports.values():
        expected = [dell.MACS] if record["capability"] == "macs" else record["direct_requests"]
        assert transport.requests == [(path, 200) for path in expected]


def test_basic_dell_bios_scoped_fallback(monkeypatch):
    from nodetools_runtime.errors import CapUnsupported
    device = SimpleNamespace(vars={}, redfish=Mock())
    device.redfish.get.side_effect = [{"Attributes": {}}, {"RegistryEntries": []}]
    adapter = dell.Dell()
    fallback = Mock(return_value=["profile"])
    monkeypatch.setattr(adapter, "_profile_settings", fallback)
    assert adapter.bios(device, None) == ["profile"]
    assert [call.args[0] for call in device.redfish.get.call_args_list] == [
        dell.BIOS, dell.BIOS + "/BiosRegistry"]
    device.vars["system_id"] = "other"
    with pytest.raises(CapUnsupported):
        adapter.bios(device, None)
    fallback.assert_called_once_with(device)
    assert device.redfish.get.call_count == 2


@pytest.fixture
def vac():
    from nodetools_runtime.subjects import power
    data = redfish_snapshot.load(DIR / CASES[0]["fixture"])["resources"]
    chassis = dell.BASE.rstrip("/")
    docs = {key: data[key]["body"] for key in (chassis, dell.SYSTEM)}
    for resource in docs.values():
        resource["PowerState"] = "Off"
    node = SimpleNamespace(name="fixture", role="compute", vars={}, odm=dell.XE9780(),
                           redfish=Mock(), ipmi=Mock())
    node.redfish.get.side_effect = docs.get
    target = chassis + "/Actions/Oem/DellOemChassis.ExtendedReset"
    docs[chassis]["Actions"] = {"Oem": {"#DellOemChassis.ExtendedReset": {
        "target": target, "FinalState@Redfish.AllowableValues": ["Off", "On"]}}}
    return node, docs, target, lambda: power.collect(node, "reseat", None)


@pytest.mark.parametrize("types", [[], ["PowerCycle"]])
def test_reseat_no_unadvertised_post(vac, types):
    from nodetools_runtime.errors import CapUnsupported
    node, docs, target, run = vac
    docs[dell.BASE.rstrip("/")]["Actions"] = {
        "#Chassis.Reset": {"ResetType@Redfish.AllowableValues": types}}
    with pytest.raises(CapUnsupported, match="No reset requested"):
        run()
    node.redfish.post.assert_not_called()
    assert not node.ipmi.mock_calls


@pytest.mark.parametrize("status", [200, 202, 204])
def test_virtual_ac_cycle(vac, status):
    node, docs, target, run = vac
    node.redfish.post.return_value = status, {}
    assert "accepted" in run()[0]
    node.redfish.post.assert_called_once_with(target, {"ResetType": "PowerCycle", "FinalState": "Off"})
    assert not node.ipmi.mock_calls


@pytest.mark.parametrize("case", ["on", "transition", "wrong_host", "manager", "link", "selector",
                                  "wrong_target", "wrong_state"])
def test_virtual_ac_cycle_guards(vac, case):
    from nodetools_runtime.errors import CapUnsupported
    node, docs, target, run = vac
    host, chassis = docs[dell.SYSTEM], docs[dell.BASE.rstrip("/")]
    if case == "on":
        host["PowerState"] = "On"
    elif case == "transition":
        chassis["PowerState"] = "PoweringOff"
    elif case == "wrong_host":
        host["Model"] = "Other"
    elif case == "manager":
        chassis["Links"]["ManagedBy"] = [{"@odata.id": "/redfish/v1/Managers/HGX_BMC_0"}]
    elif case == "link":
        host["Links"]["Chassis"] = []
    elif case == "selector":
        node.vars["chassis_id"] = "HGX_Chassis_0"
    else:
        action = {"target": target if case == "wrong_state" else "/other",
                  "FinalState@Redfish.AllowableValues": ["On"]}
        chassis["Actions"] = {"Oem": {"#DellOemChassis.ExtendedReset": action}}
    with pytest.raises(CapUnsupported):
        run()
    node.redfish.post.assert_not_called()
    assert not node.ipmi.mock_calls


@pytest.mark.parametrize("response", [(500, {}), (200, {"error": {}}), None])
def test_virtual_ac_cycle_no_retry(vac, response):
    node, docs, target, run = vac
    if response is None:
        node.redfish.post.side_effect = TransportError("disconnect")
    else:
        node.redfish.post.return_value = response
    with pytest.raises(TransportError, match="unknown" if response is None else "failed"):
        run()
    assert node.redfish.post.call_count == 1 and not node.ipmi.mock_calls


def test_virtual_ac_cycle_cli(vac, tmp_path, monkeypatch, capsys):
    node, docs, target, _ = vac
    inv = tmp_path / "inventory.ini"
    inv.write_text(DEFAULTS + "[compute]\nfixture host=192.0.2.1 gpu=b300\n")
    rf = node.redfish
    rf.read_error = None
    rf.transport_errors = 0
    rf.post.return_value = (202, {})
    monkeypatch.setattr(runtime, "Redfish", lambda *a, **kw: rf)
    monkeypatch.setattr(runtime, "Ipmi", lambda *a, **kw: node.ipmi)
    monkeypatch.setattr(scan, "load", lambda device: None)
    assert cli.main(["nodepower", "fixture", "reseat", "-i", str(inv)]) == 0
    assert "completion unverified" in capsys.readouterr().out
    rf.post.assert_called_once_with(target, {"ResetType": "PowerCycle", "FinalState": "Off"})
    node.ipmi.power.assert_not_called()


def test_xe9780_recorded_jobs(activation_device):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a

    device, data, rac = activation_device
    path = a.JOBS + "?$expand=*($levels=1)"
    sample = Path(__file__).with_name("fixtures") / "xe9780-bios-jobs.json"
    data[path] = json.loads(sample.read_text())
    lines = a.job(device, "jobs", device.options)
    assert len(lines) == 5
    assert all(line.endswith("Completed 100% OK") for line in lines)
    device.options.bios_dry_run = True
    assert "Preview only" in a.job(device, "apply", device.options)[-1]
    data[path]["Members"].pop()
    with pytest.raises(TransportError, match="incomplete"):
        a.job(device, "apply", device.options)
    rac.run.assert_not_called()
    device.redfish.patch.assert_not_called()

@pytest.mark.parametrize("case", ["standard", "both", "wrong_target", "on", "failed"])
def test_reseat_full_power_cycle(vac, case):
    from nodetools_runtime.errors import CapUnsupported
    node, docs, _, run = vac
    path = dell.BASE.rstrip("/")
    target = path + "/Actions/Chassis.Reset"
    actions = docs[path]["Actions"]
    if case == "standard":
        actions.clear()
    actions["#Chassis.Reset"] = {"target": "/other" if case == "wrong_target" else target,
                                 "ResetType@Redfish.AllowableValues": ["PowerCycle", "FullPowerCycle"]}
    if case == "on":
        docs[dell.SYSTEM]["PowerState"] = "On"
    if case in ("wrong_target", "on"):
        with pytest.raises(CapUnsupported):
            run()
        node.redfish.post.assert_not_called()
        return
    node.redfish.post.return_value = (404 if case == "failed" else 202), {}
    if case == "failed":
        with pytest.raises(TransportError, match="404"):
            run()
    else:
        assert "expected to power on" in run()[0]
    node.redfish.post.assert_called_once_with(target, {"ResetType": "FullPowerCycle"})
    assert not node.ipmi.mock_calls


@pytest.mark.parametrize("flags", [[], ["--jobs", "2"], ["--dry-run"]])
def test_batch_apply_isolated(tmp_path, monkeypatch, capsys, flags):
    from threading import Barrier
    inv = tmp_path / "hosts.ini"
    inv.write_text(DEFAULTS + "[compute]\nx1 host=192.0.2.1\nx2 host=192.0.2.2\n")
    barrier = Barrier(2)
    calls = []

    def one(self, host):
        barrier.wait(timeout=5)
        calls.append((host.name, self.options.action, self.options.bios_dry_run))
        if host.name == "x1":
            return self._result(host, error="job conflict")
        return self._result(host, lines=["x2: processed"])

    monkeypatch.setattr(runtime.InfoRunner, "_one", one)
    assert cli.main(["nodebios", "-i", str(inv), "x1,x2", "apply"] + flags) == 1
    assert sorted(calls) == [(n, "apply", "--dry-run" in flags) for n in ("x1", "x2")]
    out = capsys.readouterr().out
    assert "job conflict" in out and "x2: processed" in out


def test_apply_scheduled(activation_device):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a
    from nodetools_runtime.errors import CapUnsupported
    d, data, rac = activation_device
    data[a.BIOS + "/Settings"]["Attributes"] = {"SubNumaCluster": "Disabled"}
    row = data[a.JOBS + "/JID_123"]
    row["JobStatus"] = "OK"
    q = data[a.JOBS + "?$expand=*($levels=1)"]
    q.update({"Members": [row], "Members@odata.count": 1})
    for preview in (True, False):
        d.options.bios_dry_run = preview
        assert "JID_123 already Scheduled" in " ".join(a.job(d, "apply", d.options))
    row["JobStatus"] = "Warning"
    with pytest.raises(CapUnsupported, match="conflicting"):
        a.job(d, "apply", d.options)
    rac.run.assert_not_called()
    d.redfish.post.assert_not_called()


def test_xe_portable_preset_and_pending(policy_device):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    from nodetools_runtime.errors import CapUnsupported
    d = policy_device
    sys = d.redfish.get(b.SYSTEM)
    sys["BiosVersion"] = "1.10.5"
    sys["ProcessorSummary"]["Model"] = "Intel Xeon 6789P"
    assert "preview" in b.apply(d, dry_run=True)[-1]
    pending = d.redfish.get(b.BIOS + "/Settings")["Attributes"]
    pending["Other"] = "Enabled"
    for base in (True, False):
        with pytest.raises(CapUnsupported, match="Other"):
            b.apply(d, base=base)
    d.redfish.patch.assert_not_called()
    pending.clear()
    b.apply(d, base=True)
    d.redfish.patch.assert_called_once()
    sys["Manufacturer"] = "Other"
    with pytest.raises(CapUnsupported):
        b.apply(d, dry_run=True)


@pytest.mark.parametrize("case", ["busy", "late", "missing", "expired", "failed"])
def test_schedule_budget_and_status(activation_device, case):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a
    d, data, rac = activation_device
    ok = data[a.JOBS + "/JID_123"]
    busy = dict(ok, Oem={}, MessageId="IDRAC.2.19.JCP024")
    d.redfish._deadline = 0 if case == "expired" else None
    if case == "late":
        d.redfish.get.side_effect = [busy] * 6 + [ok]
        assert "Scheduled" in a.create_job(d)
    else:
        if case == "missing":
            del ok["JobStatus"]
            assert not a.scheduled_ok(ok, "JID_123")
        elif case == "busy":
            ok.update(busy)
        elif case == "failed":
            ok.update(JobState="Exception", Oem={})
        match = dict(busy="JCP024", expired="deadline", failed="Exception").get(case, "unconfirmed")
        with pytest.raises(TransportError, match=match):
            a.create_job(d)
    assert rac.run.call_count == (0 if case == "expired" else 1)
    d.redfish.post.assert_not_called()


@pytest.mark.parametrize("state,oem,message,expected", [
    ("Starting", "Scheduled", "IDRAC.2.19.JCP024", "JCP024"),
    ("Completed", "Running", "", "Completed (Dell=Running)"),
    ("Running", "Scheduled", "", "Running (Dell=Scheduled)"),
    ("Failed", "Scheduled", "", "Failed (Dell=Scheduled)"),
])
def test_dell_conflicting_queue_blocks_repeat_apply(activation_device, state, oem, message, expected):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a
    from nodetools_runtime.errors import CapUnsupported

    d, data, rac = activation_device
    data[a.BIOS + "/Settings"]["Attributes"] = {"SubNumaCluster": "Disabled"}
    # Detail still says Scheduled. The queue alone must prevent premature reuse.
    row = dict(data[a.JOBS + "/JID_123"], JobState=state, MessageId=message,
               Oem={"Dell": {"OemJobState": oem}})
    data[a.JOBS + "?$expand=*($levels=1)"].update({"Members": [row], "Members@odata.count": 1})
    assert expected in " ".join(a.job(d, "jobs", d.options))
    with pytest.raises(CapUnsupported):
        a.idle(d)
    for _ in range(2):
        with pytest.raises(CapUnsupported, match="conflicting"):
            a.job(d, "apply", d.options)
    rac.run.assert_not_called()
    d.redfish.post.assert_not_called()
    d.redfish.patch.assert_not_called()


def test_dell_busy_overrides_scheduled_until_clear(activation_device):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a
    from nodetools_runtime.oem.vendors.dell.hgx import pxe_binding
    from nodetools_runtime.errors import CapUnsupported

    d, data, rac = activation_device
    ok = data[a.JOBS + "/JID_123"]
    busy = dict(ok, Oem={"Dell": {"OemJobState": "Scheduled", "MessageId": "IDRAC.2.19.JCP024"}})
    data[a.JOBS + "?$expand=*($levels=1)"].update({"Members": [ok], "Members@odata.count": 1})
    data[a.JOBS + "/JID_123"] = busy
    with pytest.raises(CapUnsupported, match="JCP024.*nodetask.*JID_123"):
        pxe_binding.scheduled(d, True)
    rac.run.assert_not_called()
    d.redfish.get.reset_mock()
    d.redfish.get.side_effect = [busy, ok]
    assert "Scheduled" in a.create_job(d)
    assert d.redfish.get.call_count == 2
    assert rac.run.call_count == 1


def test_dell_prefer_preserves_unrelated_pending_order(activation_device):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a
    from nodetools_runtime.errors import CapUnsupported
    d, data, rac = activation_device
    row = Mock(key="Boot0001", fields={"port": "NIC.Slot.6-1", "slot": "6"}, mac="001122334455")
    order = ["Boot0001", "Boot0002"]
    for preview in (True, False):
        with pytest.raises(CapUnsupported) as exc:
            a.prefer(d, [row], {"slot": "6"}, "ipv4", {}, order, order[::-1], preview)
        assert "pending=Boot0002,Boot0001 target=Boot0001,Boot0002" in str(exc.value)
        assert f"./nodebootorder {d.name}" in str(exc.value)
    rac.run.assert_not_called()
    d.redfish.patch.assert_not_called()


@pytest.mark.parametrize("case", ["dual", "function", "ambiguous", "wrong_port", "duplicate", "missing"])
def test_xe9780_slot_mac_fallback(monkeypatch, case):
    import csv
    record = next(r for r in CASES if r["capability"] == "macs")
    runner, host, t = replay(record, monkeypatch)
    rows = t.records[dell.MACS]["body"]["Members"]
    expected = [(dell.MACS, 200)]
    addresses = {}
    for row in rows:
        key = row["Id"]
        if not key.startswith("NIC.Slot.6-"):
            addresses[key] = row["MACAddress"]
            continue
        row.pop("MACAddress", None)
        row.update(UefiDevicePath=None, SpeedMbps=None, LinkStatus="LinkUp")
        port = key.split("-")[1]
        mac = "02:11:22:33:44:0" + port
        addresses[key] = mac if case in ("dual", "function") else "null"
        for collection in ("NetworkDeviceFunctions", "NetworkPorts"):
            for kind in ("NIC", "InfiniBand"):
                adapter = kind + ".Slot.6"
                ident = adapter + "-" + port
                if collection == "NetworkDeviceFunctions" and kind == "NIC":
                    ident += "-1"
                uri = dell.BASE + f"NetworkAdapters/{adapter}/{collection}/{ident}"
                body = {"Id": ident, "@odata.id": uri}
                status = 200
                if collection == "NetworkDeviceFunctions" and kind == "NIC":
                    if case == "function":
                        body["Ethernet"] = {"PermanentMACAddress": mac}
                    else:
                        status = 404
                if collection == "NetworkPorts" and kind == "InfiniBand":
                    body["AssociatedNetworkAddresses"] = [mac]
                    if case == "ambiguous":
                        body["AssociatedNetworkAddresses"].append("02:11:22:33:44:99")
                    if case == "wrong_port":
                        body["Id"] = adapter + "-9"
                    if case == "duplicate":
                        body["AssociatedNetworkAddresses"] = ["02:11:22:33:44:88"]
                    if case == "missing":
                        status = 404
                t.records[uri] = {"status": status, "body": body}
                expected.append((uri, status))
            if case == "function":
                break
    result = runner._one(host)
    assert not result["error"] and t.requests == expected + [(dell.ADAPTERS, 200)]
    actual = list(csv.reader(line.split(": ", 1)[1] for line in result["lines"]))
    assert [r[:2] for r in actual] == [[key, value] for key, value in addresses.items()]
    assert sum(r[2:] == ["null", "LinkUp", "null"] for r in actual if r[0].startswith("NIC.Slot.6-")) == 2


def test_mixed_ib_inventory(monkeypatch):
    runner, host, t = replay(next(r for r in CASES if r["capability"] == "macs"), monkeypatch)
    root = dell.BASE + "NetworkAdapters"
    page = root + "?page=2"
    expected = [(dell.MACS, 200), (dell.ADAPTERS, 200), (page, 200)]
    cards, extra = [], []
    for suffix, model, ports in [
        ("Embedded.1", "BlueField-3", []), ("Slot.4", "NVIDIA ConnectX-8", []),
        ("Slot.6", "BlueField-3 DPU", [1, 2, 3]), ("Slot.9", "NVIDIA BlueField-4", [2, 1]),
        ("Slot.12", "BlueField-2", [1]),
    ]:
        ident = "InfiniBand." + suffix
        path = root + "/" + ident
        coll = path + "/NetworkPorts"
        cards.append({"@odata.id": path, "Id": ident, "Model": model, "NetworkPorts": {"@odata.id": coll}})
        if not ports:
            continue
        expected.append((coll, 200))
        members = []
        for n in ports:
            key = f"{ident}-{n}"
            uri = coll + "/" + key
            members.append({"@odata.id": uri})
            mac = f"02:00:00:00:{len(cards):02d}:{n:02d}"
            body = {"@odata.id": uri, "Id": key, "ActiveLinkTechnology": "InfiniBand",
                    "AssociatedNetworkAddresses": ["01:02:03:04:05:06:07:08", mac], "LinkStatus": "Down"}
            t.records[uri] = {"status": 200, "body": body}
            expected.append((uri, 200))
            if suffix != "Slot.6" or n == 3:
                extra.append(f"snapshot: {key},{mac},null,Down,null")
        t.records[coll] = {"status": 200, "body": {"Members": members}}
    t.records[dell.ADAPTERS] = {"status": 200, "body": {"Members": cards[:2], "Members@odata.nextLink": page}}
    t.records[page] = {"status": 200, "body": {"Members": cards[2:]}}
    result = runner._one(host)
    assert not result["error"] and t.requests == expected
    assert result["lines"][4:] == extra


def test_latency_bias_echo(activation_device):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a, bios as b
    from nodetools_runtime.errors import CapUnsupported
    d, data, rac = activation_device
    active = data[b.BIOS]["Attributes"]
    active.update(EnergyPerformanceBias="MaxPower", LatencyOptimizedMode="Disabled")
    staged = data[b.BIOS + "/Settings"]["Attributes"]

    def write(path, body):
        assert "EnergyPerformanceBias" not in body["Attributes"]
        staged.update(body["Attributes"], EnergyPerformanceBias="MaxPower")
        return 200, {}

    d.redfish.patch.side_effect = write
    b.apply(d)
    assert "Already staged" in b.apply(d)[-1]
    d.options.bios_dry_run = True
    assert "EnergyPerformanceBias=MaxPower" in " ".join(a.job(d, "apply", d.options))
    data[b.BIOS + "/Settings"]["Attributes"] = {"EnergyPerformanceBias": "MaxPower"}
    with pytest.raises(CapUnsupported, match="EnergyPerformanceBias"):
        a.job(d, "apply", d.options)
    for extra in ({"EnergyPerformanceBias": "Balanced"}, {"Other": "MaxPower"},
                  {"LatencyOptimizedMode": None}):
        data[b.BIOS + "/Settings"]["Attributes"] = {**staged, **extra}
        with pytest.raises(CapUnsupported):
            b.apply(d)
        with pytest.raises(CapUnsupported):
            a.job(d, "apply", d.options)
    assert d.redfish.patch.call_count == 1
    rac.run.assert_not_called()


@pytest.mark.parametrize("mode", ["Custom", "PerfPerWattOptimizedDapc", "PerfOptimized"])
def test_dell_performance_bias(policy_device, mode):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    d = policy_device
    active = d.redfish.get(b.BIOS)["Attributes"]
    active.update(b.OPT_INTEL, SysProfile=mode, EnergyPerformanceBias="LowPower")
    fields = d.redfish.get(b.BIOS + "/BiosRegistry")["RegistryEntries"]["Attributes"]
    bias = next(r for r in fields if r["AttributeName"] == "EnergyPerformanceBias")
    bias["ReadOnly"] = mode != "Custom"
    lines = " ".join(b.apply(d))
    assert "target=MaxPower" in lines
    if mode == "Custom":
        d.redfish.patch.assert_called_once_with(b.BIOS + "/Settings", {"Attributes": {
            "EnergyPerformanceBias": "MaxPower"}})
    else:
        assert "verify after activation" in lines
        d.redfish.patch.assert_called_once_with(b.BIOS + "/Settings", {"Attributes": {
            "SysProfile": "Custom"}})


def test_os_dbpm_transition(activation_device):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a, bios as b
    from nodetools_runtime.errors import CapUnsupported
    d, data, rac = activation_device
    active = data[b.BIOS]["Attributes"]
    active.update(EnergyPerformanceBias="MaxPower", ControlledTurbo="Disabled")
    pending = data[b.BIOS + "/Settings"]["Attributes"]
    pending.update(LogicalProc="Enabled", SubNumaCluster="Disabled", WorkloadProfile="NotConfigured",
                   EnergyPerformanceBias="MaxPower", LatencyOptimizedMode="Enabled")

    def write(path, body):
        assert body == {"Attributes": {"SysProfile": "Custom", "ProcPwrPerf": "OsDbpm",
                                       "ProcC1E": "Enabled", "ProcCStates": "Enabled"}}
        pending.update(body["Attributes"], ControlledTurbo="Disabled")
        pending.pop("EnergyPerformanceBias")
        active.pop("EnergyPerformanceBias")
        return 200, {}

    d.redfish.patch.side_effect = write
    b.apply(d)
    assert "Already staged" in b.apply(d)[-1]
    d.options.bios_dry_run = True
    assert "ProcPwrPerf=OsDbpm" in " ".join(a.job(d, "apply", d.options))
    for key, value in (("ProcPwrPerf", "MaxPerf"), ("ControlledTurbo", "Enabled"),
                       ("SysProfile", "PerfOptimized"), ("Foreign", "Disabled")):
        data[b.BIOS + "/Settings"]["Attributes"] = {**pending, key: value}
        with pytest.raises(CapUnsupported):
            a.job(d, "apply", d.options)
    assert d.redfish.patch.call_count == 1
    rac.run.assert_not_called()


@pytest.mark.parametrize("base", [True, False])
@pytest.mark.parametrize("enum", [True, False])
def test_dell_network_defaults(policy_device, base, enum):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    d = policy_device
    attrs = d.redfish.get(b.BIOS)["Attributes"]
    attrs.update(b.OPT_INTEL, ErrPrompt="Enabled", NumberOfPxeDevices=1)
    expected = {"ErrPrompt": "Disabled", "NumberOfPxeDevices": 4}
    if enum:
        fields = d.redfish.get(b.BIOS + "/BiosRegistry")["RegistryEntries"]["Attributes"]
        field = next(f for f in fields if f["AttributeName"] == b.COUNT)
        field.update(Type="Enumeration", Value=[dict(ValueName=v) for v in ("1", "4")])
        attrs[b.COUNT] = "1"
        expected[b.COUNT] = "4"
    for kind in ("Pxe", "Http"):
        for i in range(1, 5):
            key = f"{kind}Dev{i}EnDis"
            attrs[key] = "Disabled"
            expected[key] = "Enabled"
    b.apply(d, base=base, dry_run=True)
    d.redfish.patch.assert_not_called()
    b.apply(d, base=base)
    b.apply(d, base=base)
    d.redfish.patch.assert_called_once_with(b.BIOS + "/Settings", {"Attributes": expected})
    assert b.matches_preset(attrs, expected, b.OPT_INTEL)


def test_dell_opt_requires_profile_unlock(policy_device):
    from nodetools_runtime.errors import CapUnsupported
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    d = policy_device
    d.redfish.get(b.BIOS + "/BiosRegistry")["RegistryEntries"]["Dependencies"] = []
    with pytest.raises(CapUnsupported, match="ProcC1E"):
        b.apply(d)
    d.redfish.patch.assert_not_called()


def test_dell_base_preserves_opt_settings(policy_device):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    assert b.OPTIONAL_ATTRIBUTES == {
        "MemPatrolScrub", "MemRefreshRate", "EnergyEfficientTurbo", "CpuInterconnectBusLinkPower",
        "PcieAspmL1", "LlcPrefetch", "WorkloadConfiguration", "LatencyOptimizedMode", "EnergyPerformanceBias"}
    assert b.OPTIONAL_ATTRIBUTES <= b.OPT_INTEL.keys()
    assert b.AUDIT_ONLY.keys().isdisjoint(b.OPT_INTEL)
    assert len(b.BASE_INTEL) == 21
    assert b.BASE_INTEL.items() <= b.OPT_INTEL.items()
    assert set(b.OPT_INTEL) - set(b.BASE_INTEL) == {
        "SysProfile", "WorkloadProfile", "ProcPwrPerf", "ProcTurboMode", "ProcCStates",
        "ProcC1E", "MonitorMwait", "MemFrequency",
        "LatencyOptimizedMode", "EnergyPerformanceBias", "LlcPrefetch", "WorkloadConfiguration",
        "EnergyEfficientTurbo", "CpuInterconnectBusLinkPower", "PcieAspmL1"}
    d = policy_device
    a = d.redfish.get(b.BIOS)["Attributes"]
    a.update(b.BASE_INTEL)
    for name in b.OPT_INTEL.keys() - b.BASE_INTEL.keys():
        a.pop(name, None)
    preview = " ".join(b.apply(d, base=True, dry_run=True))
    assert all(name not in preview for name in b.OPT_INTEL.keys() - b.BASE_INTEL.keys())
    assert "no changes required" in b.apply(d, base=True)[-1]
    d.redfish.patch.assert_not_called()


def test_apply_mixed_http_and_cpu_preset(activation_device):
    from nodetools_runtime.errors import CapUnsupported
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a
    d, data, rac = activation_device
    pending = data[a.BIOS + "/Settings"]["Attributes"]
    pending.clear()
    pending.update(HttpDev1EnDis="Enabled", ProcCStates="Enabled", ProcC1E="Enabled")
    d.options.bios_dry_run = True
    preview = " ".join(a.job(d, "apply", d.options))
    assert "HttpDev1EnDis=Enabled" in preview and "ProcC1E=Enabled" in preview
    for key in ("Foreign", "ProcCStates", "HttpDev1EnDis"):
        data[a.BIOS + "/Settings"]["Attributes"] = {**pending, key: "Disabled"}
        with pytest.raises(CapUnsupported):
            a.job(d, "apply", d.options)
    rac.run.assert_not_called()


@pytest.mark.parametrize("point", ["IssOp1", "IssOp2"])
def test_dell_opt_preserves_sst(activation_device, point):
    from nodetools_runtime.errors import CapUnsupported
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a, bios as b
    d, data, rac = activation_device
    active = data[b.BIOS]["Attributes"]
    active.update(b.OPT_INTEL, DynamicIss="Disabled", ProcIssSetting=point)
    pending = data[b.BIOS + "/Settings"]["Attributes"]
    pending.clear()
    for base in (True, False):
        assert "ProcIssSetting" not in " ".join(b.apply(d, base=base))
    d.redfish.patch.assert_not_called()
    pending["ProcIssSetting"] = "IssOp2" if point == "IssOp1" else "IssOp1"
    with pytest.raises(CapUnsupported):
        b.apply(d)
    with pytest.raises(CapUnsupported):
        a.staged(d)
    d.redfish.patch.assert_not_called()


@pytest.mark.parametrize("base", [True, False])
def test_dell_memory_mode_preset(activation_device, base):
    from nodetools_runtime.oem.vendors.dell.hgx import activation as a, bios as b
    d, data, rac = activation_device
    active = data[b.BIOS]["Attributes"]
    active.update(b.OPT_INTEL, MemOpMode="MirrorMode")
    fields = data[b.BIOS + "/BiosRegistry"]["RegistryEntries"]["Attributes"]
    row = next(f for f in fields if f["AttributeName"] == "MemOpMode")
    row["Value"] = [dict(ValueName=v) for v in ("MirrorMode", "OptimizerMode")]
    pending = data[b.BIOS + "/Settings"]["Attributes"]
    pending.clear()
    preview = " ".join(b.apply(d, dry_run=True, base=base))
    assert "redundancy" in preview and "target=OptimizerMode change" in preview
    d.redfish.patch.assert_not_called()

    def write(path, body):
        pending.update(body["Attributes"])
        return 200, {}

    d.redfish.patch.side_effect = write
    b.apply(d, base=base)
    assert "target=OptimizerMode pending" in " ".join(b.apply(d, base=base))
    d.options.bios_dry_run = True
    assert "MemOpMode=OptimizerMode" in " ".join(a.job(d, "apply", d.options))
    active.update(pending)
    pending.clear()
    row.pop("Value")
    row["ReadOnly"] = True
    assert "target=OptimizerMode matched" in " ".join(b.apply(d, base=base))
    d.redfish.patch.assert_called_once_with(b.BIOS + "/Settings", {"Attributes": {"MemOpMode": "OptimizerMode"}})
    rac.run.assert_not_called()


@pytest.mark.parametrize("problem", ["locked", "unknown", "conflict"])
def test_dell_memory_mode_refuses_unsafe_write(policy_device, problem):
    from nodetools_runtime.errors import CapUnsupported
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    d = policy_device
    d.redfish.get(b.BIOS)["Attributes"]["MemOpMode"] = "MirrorMode"
    fields = d.redfish.get(b.BIOS + "/BiosRegistry")["RegistryEntries"]["Attributes"]
    row = next(f for f in fields if f["AttributeName"] == "MemOpMode")
    row["Value"] = [dict(ValueName=v) for v in ("MirrorMode", "OptimizerMode")]
    if problem == "locked":
        row["ReadOnly"] = True
    elif problem == "unknown":
        row["Value"] = []
    else:
        d.redfish.get(b.BIOS + "/Settings")["Attributes"]["MemOpMode"] = "MirrorMode"
    with pytest.raises(CapUnsupported, match="MemOpMode"):
        b.apply(d, base=True)
    d.redfish.patch.assert_not_called()


def test_dell_txt_echo_only_with_virtualization_transition():
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    current = dict(IntelTxt="Off", ProcVirtualization="Enabled")
    pending = dict(IntelTxt="Off", ProcVirtualization="Disabled")
    assert b.matches_preset(current, pending, b.OPT_INTEL)
    assert not b.matches_preset(dict(current, IntelTxt="On"), pending, b.OPT_INTEL)
    assert not b.matches_preset(current, dict(pending, IntelTxt="On"), b.OPT_INTEL)
    assert not b.matches_preset(current, {"IntelTxt": "Off"}, b.OPT_INTEL)
    assert not b.matches_preset(current, dict(pending, TpmCommand="Clear"), b.OPT_INTEL)


@pytest.mark.parametrize("base", [True, False])
def test_dell_physical_address_limit(policy_device, base):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    d = policy_device
    attrs = d.redfish.get(b.BIOS)["Attributes"]
    attrs.update(b.OPT_INTEL, CpuPaLimit="Enabled")
    d.redfish.get(b.BIOS + "/Settings")["Attributes"].clear()
    preview = " ".join(b.apply(d, base=base, dry_run=True))
    assert "CpuPaLimit current=Enabled pending=None target=Disabled change" in preview
    d.redfish.patch.assert_not_called()
    b.apply(d, base=base)
    d.redfish.patch.assert_called_once_with(b.BIOS + "/Settings", {"Attributes": {"CpuPaLimit": "Disabled"}})


def test_dell_pa_limit_rejects_integrity_change():
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    a = dict(CpuPaLimit="Enabled", GlbMemIntegrity="Disabled")
    p = dict(CpuPaLimit="Disabled", GlbMemIntegrity="Disabled")
    assert b.matches_preset(a, p, b.OPT_INTEL)
    assert not b.matches_preset(dict(a, GlbMemIntegrity="Enabled"), p, b.OPT_INTEL)
    assert not b.matches_preset(a, dict(GlbMemIntegrity="Disabled"), b.OPT_INTEL)
    assert not b.matches_preset(a, dict(p, GlbMemIntegrity="Enabled"), b.OPT_INTEL)



def test_bios_display_readonly_name(policy_device, monkeypatch):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    fields = policy_device.redfish.get(b.BIOS + "/BiosRegistry")["RegistryEntries"]["Attributes"]
    row = next(item for item in fields if item["AttributeName"] == "SysProfile")
    row["ReadOnly"] = True
    provider = dell.XE9780()
    assert any(": SysProfile=" in line for line in provider.bios(policy_device, None))
    assert row["ReadOnly"] is True
    monkeypatch.setattr(provider, "_racadm", lambda *args: "[Key=BIOS.Setup.1-1#SysProfileSettings]\n#Mode=A#B")
    assert provider._profile_settings(policy_device)[-1].endswith(": Mode=A#B")


def test_dell_opt_delta_and_check(policy_device):
    from nodetools_runtime.oem.vendors.dell.hgx import bios as b
    d = policy_device
    active = d.redfish.get(b.BIOS)["Attributes"]
    active.update(b.OPT_INTEL, LlcPrefetch="Enabled", MadtCoreEnumeration="RoundRobin")
    pending = d.redfish.get(b.BIOS + "/Settings")["Attributes"]
    pending.clear()
    pending["MadtCoreEnumeration"] = "Linear"
    rows = d.redfish.get(b.BIOS + "/BiosRegistry")["RegistryEntries"]["Attributes"]
    field = next(row for row in rows if row["AttributeName"] == "LlcPrefetch")
    field.update(Hidden=False, ReadOnly=False, Type="Enumeration",
                 Value=[dict(ValueName=v) for v in ("Enabled", "Disabled")])
    report = dell.XE9780().bios(d, "opt-check")
    assert any("LlcPrefetch" in r and "DIFF" in r for r in report)
    assert any("MadtCoreEnumeration" in r and "PENDING" in r for r in report)
    b.apply(d, base=True)
    b.apply(d, dry_run=True)
    d.redfish.patch.assert_not_called()
    b.apply(d)
    b.apply(d)
    d.redfish.patch.assert_called_once_with(b.BIOS + "/Settings", {"Attributes": {"LlcPrefetch": "Disabled"}})
    assert pending["MadtCoreEnumeration"] == "Linear"
    d.redfish.post.assert_not_called()
    pending["LlcPrefetch"] = "Enabled"
    assert any("CONFLICT" in r for r in b.check(d))
    from nodetools_runtime.errors import CapUnsupported
    with pytest.raises(CapUnsupported, match="conflicting"):
        b.apply(d)
