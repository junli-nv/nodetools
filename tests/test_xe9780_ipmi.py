import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime import model, management_cli
from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.inventory import Inventory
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
    host = Inventory.from_text("[compute]\nx host=192.0.2.1 manager_id=iDRAC.Embedded.1\n").get("x")
    d = model.Device(host)
    d.redfish = Mock()
    d.redfish.get.side_effect = data.get
    d.ipmi = Mock()
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    return d, data


@pytest.mark.parametrize("target", [True, False])
def test_change(sample, target):
    d, data = sample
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


def test_batch(tmp_path, monkeypatch, capsys):
    p = tmp_path / "hosts.ini"
    p.write_text("[compute]\nx1 host=192.0.2.1\nx2 host=192.0.2.2\n")
    args = ["x[1-2]", "ipmi", "-i", str(p)]
    monkeypatch.setattr(management_cli.firmware_cli, "build_device", Mock(side_effect=AssertionError))
    assert management_cli.main(args + ["--set", "enable"], "nodebmc") == 1
    assert "exactly one" in capsys.readouterr().err
