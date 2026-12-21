from unittest.mock import Mock

import pytest

from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.oem.vendors.dell.hgx import bf3_link as link


@pytest.fixture
def setup(monkeypatch):
    device = Mock()
    monkeypatch.setattr(link.activation, "idle", Mock())
    monkeypatch.setattr(link.activation, "read", lambda dev, path:
                        {"Model": "PowerEdge XE9780", "Manufacturer": "Dell Inc.", "BiosVersion": "1.10.5"}
                        if path == link.activation.SYSTEM else dev.redfish.get(path))
    device.vars = {}
    rows = {name: (name, "IB", {}, ["OnReset"], "Deferred") for name in ("p1", "p2")}
    monkeypatch.setattr(link, "ports", lambda dev: rows)
    saved = {}

    def patch(path, body):
        saved[path] = dict(body, **{"@odata.id": path})
        rows[path] = (path, rows[path][1], body["Attributes"], ["OnReset"], "OnReset")
        return 202, {}

    device.redfish.patch.side_effect = patch
    attr = {"AttributeName": "NetworkLinkType", "ReadOnly": False, "Immutable": False,
            "Hidden": False, "Value": [{"ValueName": "IB"}, {"ValueName": "Ethernet"}]}
    device.redfish.get.side_effect = lambda path: (
        {"RegistryEntries": {"Attributes": [attr]}} if path.endswith(".json") else saved.get(path))
    return device, rows


@pytest.mark.parametrize("action,mode,target", [("bf3-eth", "IB", "Ethernet"), ("bf3-ib", "Ethernet", "IB")])
def test_switch(setup, action, mode, target):
    dev, rows = setup
    for name in rows:
        rows[name] = (name, mode, {}, ["OnReset"], "Deferred")
    link.run(dev, "bf3-stat")
    dev.redfish.patch.assert_not_called()
    link.run(dev, action)
    link.run(dev, action)
    assert dev.redfish.patch.call_count == 2
    for call in dev.redfish.patch.call_args_list:
        assert call.args[1] == {"Attributes": {"NetworkLinkType": target},
                                "@Redfish.SettingsApplyTime": {"ApplyTime": "OnReset"}}
    dev.redfish.post.assert_not_called()


def test_conflict(setup):
    dev, rows = setup
    link.run(dev, "bf3-ib")
    rows["p2"][2]["Other"] = "Enabled"
    with pytest.raises(CapUnsupported):
        link.run(dev, "bf3-eth")
    dev.redfish.patch.assert_not_called()


def test_partial(setup):
    dev, rows = setup
    patch = dev.redfish.patch.side_effect
    dev.redfish.patch.side_effect = lambda p, b: patch(p, b) if p == "p1" else (400, {})
    with pytest.raises(TransportError, match="p2 unconfirmed.*p1"):
        link.run(dev, "bf3-eth")


def test_registry_read_only(setup):
    dev, _ = setup
    dev.redfish.get("test.json")["RegistryEntries"]["Attributes"][0]["ReadOnly"] = True
    with pytest.raises(CapUnsupported):
        link.run(dev, "bf3-eth")
    dev.redfish.patch.assert_not_called()


def test_linked_functions_and_missing_port(monkeypatch):
    dev = Mock()
    monkeypatch.setattr(link.activation, "idle", Mock())
    dev.redfish.get.side_effect = lambda path: {"@odata.id": path, "Status": {"State": "Enabled"}}
    card = link.ROOT + "/Adapter-A"
    base = card + "/NetworkDeviceFunctions"
    physical = card + "/Ports"
    funcs = []
    rows = {link.ROOT: [(card, dict(Id="Adapter-A", Model="BlueField 3 DPU"))],
            physical: [(physical + "/" + k, dict(Id=k, Status={"State": "Disabled"}))
                       for k in ("left", "right")], base: funcs}

    def add(name, port):
        ref = {"@odata.id": physical + "/" + port}
        funcs.append((base + "/" + name, dict(Id=name, Links={"PhysicalNetworkPortAssignment": ref})))

    def read(device, path):
        if path.endswith("/Settings"):
            return {"Attributes": {}}
        return {"Attributes": {"NetworkLinkType": "Ethernet"},
                "@Redfish.Settings": {"SettingsObject": {"@odata.id": path + "/Settings"},
                                      "SupportedApplyTimes": ["OnReset"]}}

    monkeypatch.setattr(link.boot_nics, "members", lambda d, path, required: rows[path])
    monkeypatch.setattr(link.activation, "read", read)
    monkeypatch.setattr(link, "check_host", Mock())
    assert all("Unknown" in line for line in link.run(dev, "bf3-stat"))
    with pytest.raises(CapUnsupported, match="No configurable"):
        link.run(dev, "bf3-ib")
    add("func-72", "right")
    lines = link.run(dev, "bf3-stat")
    assert any("left Ports.State=Disabled NetworkPorts.State=Enabled Mode=Unknown" in line for line in lines)
    assert any("func-72 Mode=Ethernet" in line for line in lines)
    result = link.run(dev, "bf3-eth")
    assert any("WARNING" in line and "left" in line for line in result)
    assert result[-1] == "Result: 1 ready, 0 pending, 1 skipped"
    dev.redfish.patch.assert_not_called()
    left = rows[physical].pop(0)
    assert "1 ready, 0 pending, 1 skipped" in link.run(dev, "bf3-eth")[-1]
    rows[physical].insert(0, left)
    add("func-19", "left")
    assert link.run(dev, "bf3-eth")[-1] == "Result: 2 ready, 0 pending, 0 skipped"
    dev.redfish.patch.assert_not_called()
    add("duplicate", "left")
    with pytest.raises(CapUnsupported, match="ambiguous"):
        link.run(dev, "bf3-stat")


@pytest.mark.parametrize("action,mode", [("bf3-eth", "IB"), ("bf3-ib", "Ethernet")])
def test_missing_first_port_stages_second_once(setup, action, mode):
    dev, rows = setup
    rows["p1"] = (None, "Unknown", {}, [], "Disabled")
    rows["p2"] = ("p2", mode, {}, ["OnReset"], "Deferred")
    for _ in range(2):
        assert "Result: 0 ready, 1 pending, 1 skipped" in link.run(dev, action)
    dev.redfish.patch.assert_called_once()
    assert dev.redfish.patch.call_args.args[0] == "p2"
    assert dev.redfish.patch.call_args.args[1]["Attributes"] == {link.KEY: link.TARGETS[action]}


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(link.time, "sleep", Mock())


def test_inventory_recovers(setup, monkeypatch):
    dev, rows = setup
    read = Mock(side_effect=[{"p2": rows["p2"]}, rows])
    monkeypatch.setattr(link, "ports", read)
    assert link.run(dev, "bf3-ib") == [
        "p1 Mode=IB (unchanged)", "p2 Mode=IB (unchanged)",
        "Result: 2 ready, 0 pending, 0 skipped"]
    assert read.call_count == 2
    dev.redfish.patch.assert_not_called()


def test_one_physical_port(setup):
    dev, rows = setup
    del rows["p1"]
    dev.name = "sample"
    for _ in range(2):
        lines = link.run(dev, "bf3-eth")
        assert lines[-1] == "Result: 0 ready, 1 pending, 1 skipped"
        assert any("sample bf3-stat" in x and "reseat" in x for x in lines)
    dev.redfish.patch.assert_called_once()
    dev.redfish.post.assert_not_called()


def test_job_busy_after_stage(setup):
    dev, rows = setup
    link.activation.idle.side_effect = [None, CapUnsupported("active JID_123")]
    lines = link.run(dev, "bf3-eth")
    assert any("Hold reboot" in x and "JID_123" in x for x in lines)
    dev.redfish.post.assert_not_called()
