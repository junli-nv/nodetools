from inventory_fixtures import DEFAULTS
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime.core import model
from nodetools_runtime.commands import management_cli
from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.core.inventory import Inventory
from nodetools_runtime.subjects import management, power
from nodetools_runtime.transport.ipmi import Ipmi

M = "/redfish/v1/Managers/iDRAC.Embedded.1"
S = "/redfish/v1/Systems/System.Embedded.1"
A = M + "/Oem/Dell/DellAttributes/iDRAC.Embedded.1"
N = M + "/NetworkProtocol"
KEY = "IPMILan.1.Enable"


@pytest.fixture
def sample(monkeypatch):
    data = json.loads((Path(__file__).parent / "fixtures/xe9780-ipmi.json").read_text())
    host = Inventory.from_text(DEFAULTS + "[compute]\nx host=192.0.2.1 manager_id=iDRAC.Embedded.1\n").get("x")
    d = model.Device(host)
    d.redfish = Mock()
    d.redfish.get.side_effect = data.get
    d.ipmi = Mock()
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    return d, data


def discover(d, data):
    d.vars.pop("manager_id")
    for host, names in ((M, ["HGX_BMC_0", "HGX_FabricManager_0"]),
                        (S, ["HGX_Baseboard_0"])):
        base = host.rsplit("/", 1)[0]
        paths = [base + "/" + name for name in names]
        data[base] = {"Members": [{"@odata.id": path} for path in paths + [host]]}
        for name, path in zip(names, paths):
            data[path] = {"Id": name}
    data["/redfish/v1/Managers/HGX_BMC_0"]["ManagerType"] = "BMC"


@pytest.mark.parametrize("auto", [True, False])
@pytest.mark.parametrize("target", [True, False])
def test_change(sample, target, auto):
    d, data = sample
    if auto:
        discover(d, data)
    attrs = data[A]["Attributes"]
    proto = data[N]["IPMI"]
    attrs[KEY] = "Disabled" if target else "Enabled"
    proto["ProtocolEnabled"] = not target
    expected = "Enabled" if target else "Disabled"

    def patch(uri, body):
        assert uri == A and body == {"Attributes": {KEY: expected}}
        attrs[KEY] = expected
        proto["ProtocolEnabled"] = target
        return 200, {}

    d.redfish.patch.side_effect = patch
    action = "enable" if target else "disable"
    assert "updated" in management.bmc(d, "ipmi", action)[0]
    assert "unchanged" in management.bmc(d, "ipmi", action)[0]
    assert d.redfish.patch.call_count == 1
    assert d.ipmi.power.call_count == (2 if target else 0)
    assert model.platform_for(d) == "hgx"


def test_ambiguous_host(sample):
    d, data = sample
    discover(d, data)
    data[S]["Links"]["ManagedBy"].append({"@odata.id": "/redfish/v1/Managers/HGX_BMC_0"})
    with pytest.raises(CapUnsupported):
        management.bmc(d, "ipmi", "enable")
    d.redfish.patch.assert_not_called()


def test_guards(sample):
    d, data = sample
    assert management.bmc(d, "ipmi") == ["IPMI over LAN Enabled"]
    data[S]["Model"] = "Other"
    with pytest.raises(CapUnsupported):
        management.bmc(d, "ipmi", "disable")
    data[N]["IPMI"]["ProtocolEnabled"] = "false"
    with pytest.raises(CapUnsupported):
        management.bmc(d, "ipmi", "disable")
    d.redfish.patch.assert_not_called()


def test_privilege_check(sample):
    d, data = sample

    def patch(uri, body):
        data[A]["Attributes"]["IPMILan.1.PrivLimit"] = "Operator"
        return 200, {}

    d.redfish.patch.side_effect = patch
    with pytest.raises(TransportError, match="privilege"):
        management.bmc(d, "ipmi", "disable")


def test_sdr():
    client = Mock()
    client._run.return_value = "CPU0 Temp | 01h | ok | 3.0 | 41 degrees C\nZero | 02h | ok | 3.1 | 0 degrees C"
    assert Ipmi.sdr(client, "Temperature") == {"CPU0 Temp": "41", "Zero": "0"}


@pytest.mark.parametrize("state", [False, True, None])
def test_diagnosis(sample, state):
    d, data = sample
    data[N]["IPMI"]["ProtocolEnabled"] = state
    d.ipmi.power.side_effect = TransportError("session failed")
    with pytest.raises(TransportError, match="session failed") as error:
        power.collect(d, None, SimpleNamespace(backend="ipmi", diagnose_ipmi=True))
    assert ("is disabled" in str(error.value)) == (state is False)
    d.redfish.patch.assert_not_called()


@pytest.mark.parametrize("args", [
    ["x", "ipmi", "--set", "yes"], ["x", "time", "--set", "disable"],
    ["x", "reset", "--set", "enable"], ["x", "info", "--set", "disable"],
])
def test_invalid(args):
    with pytest.raises(SystemExit) as error:
        management_cli.main(args, "nodebmc")
    assert error.value.code == 2


@pytest.mark.parametrize("action,flags,workers", [("enable", ["--jobs", "100"], 100),
                                                   ("enable", [], 18), ("disable", [], 18)])
def test_batch(tmp_path, monkeypatch, action, flags, workers):
    import threading
    p = tmp_path / "hosts.ini"
    names = [f"x{i}" for i in range(1, 145)]
    p.write_text(DEFAULTS + "[compute]\n" + "".join(
        f"{name} host=192.0.2.{i}\n" for i, name in enumerate(names, 1)))
    seen = []
    lock = threading.Lock()
    gate = threading.Barrier(workers, timeout=10)

    def build(host, options, **kw):
        assert options.jobs == workers
        return SimpleNamespace(name=host.name, close=lambda: None)

    def run(device, command, value, **kw):
        assert (command, value) == ("ipmi", action)
        with lock:
            seen.append(device.name)
            first = len(seen) <= workers
        if first:
            gate.wait()
        return [device.name + ": mock"]

    monkeypatch.setattr(management_cli.firmware_cli, "build_device", build)
    monkeypatch.setattr(management, "bmc", run)
    args = [",".join(names), "ipmi", "--set", action, *flags, "-i", str(p)]
    assert management_cli.main(args, "nodebmc") == 0
    assert sorted(seen) == sorted(names)


@pytest.mark.parametrize("action", [["ipmi", "--set", "enable"], ["reset"]])
def test_batch_guards(tmp_path, monkeypatch, capsys, action):
    p = tmp_path / "hosts.ini"
    p.write_text(DEFAULTS + "[compute]\nx1 host=192.0.2.1\nx2 host=192.0.2.1\n")
    build = Mock(side_effect=AssertionError)
    monkeypatch.setattr(management_cli.firmware_cli, "build_device", build)
    assert management_cli.main(["x[1-2]", *action, "-i", str(p)], "nodebmc") == 1
    reason = "exactly one" if action == ["reset"] else "share a BMC address"
    assert reason in capsys.readouterr().err
    build.assert_not_called()


@pytest.mark.parametrize("case", ["other_vendor", "wrong_server", "power_diagnosis"])
def test_unrelated_controllers_stop_at_managers(sample, case):
    d, data = sample
    discover(d, data)
    base = "/redfish/v1/Managers"
    members = data[base]["Members"]
    if case == "other_vendor":
        other = base + "/BMC_0"
        members[-1]["@odata.id"] = other
        data[other] = {"ManagerType": "BMC"}
    elif case == "wrong_server":
        data[M]["Links"]["ManagerForServers"][0]["@odata.id"] = "/redfish/v1/Systems/HGX_Baseboard_0"
    with pytest.raises(CapUnsupported, match="unique host BMC"):
        if case == "power_diagnosis":
            management.ipmi_state(d)
        else:
            management.bmc(d, "ipmi", "enable")
    assert [c.args[0] for c in d.redfish.get.call_args_list] == [base] + [m["@odata.id"] for m in members]
    d.redfish.patch.assert_not_called()


def test_host_manager_reads_only(sample):
    d, data = sample
    discover(d, data)
    data[M]["DateTime"] = "2026-12-15T07:00:00+00:00"
    assert "FirmwareVersion 1.30.60.52" in management.bmc(d, "info")
    assert management.bmc(d, "time") == [data[M]["DateTime"]]
    for action, value in (("reset", None), ("time", Mock())):
        d.redfish.get.reset_mock()
        with pytest.raises(CapUnsupported, match="unique host BMC"):
            management.bmc(d, action, value)
        assert all("/Systems" not in c.args[0] for c in d.redfish.get.call_args_list)
    d.redfish.patch.assert_not_called()
    d.redfish.post.assert_not_called()
    d.ipmi.run.assert_not_called()


@pytest.mark.parametrize("current", [True, False])
def test_enable_also_enables_sol(sample, current):
    d, data = sample
    attrs = data[A]["Attributes"]
    sol = "IPMISOL.1.Enable"
    attrs[sol] = "Disabled"
    attrs[KEY] = "Enabled" if current else "Disabled"
    data[N]["IPMI"]["ProtocolEnabled"] = current

    def patch(uri, body):
        attrs.update(body["Attributes"])
        data[N]["IPMI"]["ProtocolEnabled"] = True
        return 200, {}

    d.redfish.patch.side_effect = patch
    assert management.bmc(d, "ipmi", "enable")[1] == "SOL Enabled (updated)"
    assert management.bmc(d, "ipmi", "enable")[1] == "SOL Enabled (unchanged)"
    changes = {sol: "Enabled"}
    if not current:
        changes[KEY] = "Enabled"
    d.redfish.patch.assert_called_once_with(A, {"Attributes": changes})


@pytest.mark.parametrize("failure", ["missing", "unchanged", "privilege"])
def test_sol_guards(sample, failure):
    d, data = sample
    attrs = data[A]["Attributes"]
    attrs["IPMISOL.1.Enable"] = None if failure == "missing" else "Disabled"

    def patch(uri, body):
        if failure == "privilege":
            attrs.update(body["Attributes"])
            attrs["IPMISOL.1.MinPrivilege"] = "Operator"
        return 200, {}

    d.redfish.patch.side_effect = patch
    with pytest.raises(CapUnsupported if failure == "missing" else TransportError, match="SOL"):
        management.bmc(d, "ipmi", "enable")
    if failure == "missing":
        d.redfish.patch.assert_not_called()


@pytest.mark.parametrize("error,expected", [
    ("ipmitool not found", "management host"),
    ("IPMI request timed out", "timed out"),
    ("insufficient privilege", "privilege insufficient"),
    ("authentication failed", "authentication failed"),
    ("Unable to establish IPMI v2 / RMCP+ session", "UDP 623"),
])
def test_ipmi_check_after_enable(sample, error, expected):
    d, data = sample
    data[A]["Attributes"][KEY] = "Enabled"
    data[N]["IPMI"]["ProtocolEnabled"] = True
    d.ipmi.power.side_effect = TransportError(error)
    with pytest.raises(TransportError, match="enabled and read back.*" + expected):
        management.bmc(d, "ipmi", "enable")
    d.redfish.patch.assert_not_called()
