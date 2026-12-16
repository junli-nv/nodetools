from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime import oem
from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.subjects import bios, eventlog
from nodetools_runtime.oem.vendors.lenovo.hgx.bluefield import SYSTEM, TARGETS


def node(vendor, redfish=None):
    return SimpleNamespace(name="offline", role="compute",
                           vars={"oem": vendor, "platform": "hgx"},
                           odm=type(oem.get(vendor))(), redfish=redfish or Mock())


@pytest.mark.parametrize("preview", (True, False))
def test_dell_nic_mode_keeps_task_target_and_never_reboots(preview):
    device = node("dell")
    group = "NIC.BlueFieldInternalCpuConfiguration.1"
    slot = "NIC.Slot.6-1-1"
    state = {"value": "Enabled"}
    calls = []

    def run(unused, *args):
        calls.append(args)
        if args == ("get", "NIC.BlueFieldInternalCpuConfiguration"):
            return group + " [Key=" + slot + "#BlueFieldInternalCpuConfiguration]"
        if args[0] == "get":
            return "InternalCpuOffloadEngine=" + state["value"]
        if args[0] == "set":
            state["value"] = args[2]
            return "Object value modified successfully"
        assert args == ("jobqueue", "create", slot, "-r", "none", "-s", "TIME_NOW", "-e", "TIME_NA")
        return "Commit JID_123"
    device.odm._racadm = run
    options = SimpleNamespace(bios_dry_run=preview)
    lines = bios.collect(device, "bf3", options)
    assert lines
    if preview:
        assert len(calls) == 2 and all(c[0] == "get" for c in calls)
    else:
        assert [c[0] for c in calls] == ["get", "get", "set", "get", "jobqueue"]
        calls.clear()
        bios.collect(device, "bf3", options)
        assert [c[0] for c in calls] == ["get", "get"]
    assert not device.redfish.mock_calls


def test_dell_missing_state_prevents_partial_changes():
    device = node("dell")
    group = "NIC.BlueFieldInternalCpuConfiguration"
    device.odm._racadm = Mock(side_effect=[
        group + ".1 [Key=NIC.Slot.6-1-1#BlueFieldInternalCpuConfiguration]\n"
        + group + ".2 [Key=NIC.Slot.7-1-1#BlueFieldInternalCpuConfiguration]",
        "InternalCpuOffloadEngine=Enabled", "unknown",
    ])
    with pytest.raises(TransportError, match="missing BlueField"):
        bios.collect(device, "bf3", None)
    assert all(call.args[1] == "get" for call in device.odm._racadm.call_args_list)


@pytest.mark.parametrize("preview", (True, False))
def test_lenovo_nic_mode_only_changes_legacy_six_fields(preview):
    parent = SYSTEM + "/Bios"
    pending = parent + "/Pending"
    resources = {
        parent: {"Attributes": {key: "old" for key in TARGETS}},
        pending: {"Attributes": {"Unrelated": "preserved"}},
    }
    calls = []
    def patch(path, body, **kwargs):
        calls.append((path, body))
        resources[path]["Attributes"].update(body["Attributes"])
        return 204, None
    device = node("lenovo", SimpleNamespace(get=resources.get, patch=patch))
    lines = bios.collect(device, "bf3", SimpleNamespace(bios_dry_run=preview))
    assert len(lines) == 7
    assert resources[pending]["Attributes"]["Unrelated"] == "preserved"
    if preview:
        assert calls == []
    else:
        assert calls == [(pending, {"Attributes": TARGETS})]
        bios.collect(device, "bf3", None)
        assert len(calls) == 1


def test_lenovo_missing_bios_field_blocks_writes():
    parent = SYSTEM + "/Bios"
    resources = {parent: {"Attributes": {}}}
    rf = SimpleNamespace(get=resources.get, patch=Mock())
    with pytest.raises(CapUnsupported, match="BIOS fields"):
        bios.collect(node("lenovo", rf), "bf3", None)
    rf.patch.assert_not_called()


@pytest.mark.parametrize("vendor", ("dell", "lenovo"))
def test_bf3_stays_scoped_to_hgx(vendor):
    device = node(vendor)
    device.vars["platform"] = "nvl"
    with pytest.raises(CapUnsupported):
        bios.collect(device, "bf3", None)
    assert not device.redfish.mock_calls


def test_aivres_alarm_uses_its_own_log():
    path = "/redfish/v1/Managers/1/LogServices/Alarms/Entries"
    resources = {path: {"Members": [{"Created": "now", "Severity": "Warning", "Message": "alarm"}]}}
    rf = SimpleNamespace(get=Mock(side_effect=resources.get))
    device = node("aivres", rf)
    assert eventlog.collect(device, "alarm", None) == ["offline: now Warning alarm"]
    rf.get.assert_called_once_with(path)
    with pytest.raises(CapUnsupported, match="unavailable"):
        eventlog.collect(node("gigabyte"), "alarm", None)
