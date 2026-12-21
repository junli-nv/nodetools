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
