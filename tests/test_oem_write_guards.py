from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime import oem
from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.oem.base import Oem
from nodetools_runtime.oem.vendors.dell.hgx.models.xe9780 import XE9780
from nodetools_runtime.subjects import bios, common, power, vm


def device(adapter):
    return SimpleNamespace(name="offline", role="compute", vars={}, odm=adapter,
                           redfish=Mock(), ipmi=Mock())


@pytest.mark.parametrize("adapter", [Oem(), XE9780(), oem.get("dell"), oem.get("byd"), oem.get("inventec")])
def test_unsupported_controls_do_not_touch_transports(adapter):
    node = device(adapter)
    if not isinstance(adapter, XE9780):
        with pytest.raises(CapUnsupported):
            power.collect(node, "reseat", None)
    with pytest.raises(CapUnsupported):
        bios.collect(node, "bf3", None)
    if not adapter.vm_write_supported:
        for action in ("enable", "insert", "mount", "eject", "umount"):
            with pytest.raises(CapUnsupported):
                vm.collect(node, action, None)
    assert not node.redfish.mock_calls and not node.ipmi.mock_calls


def test_nvl_aux_requires_exact_advertisement(monkeypatch):
    node = device(oem.get("gb200"))
    target = "/redfish/v1/Chassis/Chassis_0/Actions/Oem/NvidiaChassis.AuxPowerReset"
    aux = {"target": target, "ResetType@Redfish.AllowableValues": ["PowerCycle"]}
    data = {"Actions": {"Oem": {"#NvidiaChassis.AuxPowerReset": aux}}}
    monkeypatch.setattr(common, "resource", Mock(return_value=data))
    post = Mock(return_value=(200, {}))
    monkeypatch.setattr(common, "post", post)
    with pytest.raises(CapUnsupported):
        power.collect(node, "reseat", None)
    with pytest.raises(CapUnsupported):
        bios.collect(node, "bf3", None)
    post.assert_not_called()
    aux["ResetType@Redfish.AllowableValues"] = ["AuxPowerCycle"]
    power.collect(node, "reseat", None)
    post.assert_called_once_with(node, target, {"ResetType": "AuxPowerCycle"})
    from nodetools_runtime.errors import TransportError
    post.reset_mock()
    post.return_value = (500, {})
    with pytest.raises(TransportError):
        power.collect(node, "reseat", None)
    post.assert_called_once_with(node, target, {"ResetType": "AuxPowerCycle"})
    assert not node.ipmi.mock_calls and not node.redfish.mock_calls


def test_registered_adapters_deny_unimplemented_writes():
    for registry in (oem._MODULES, oem._PLATFORM_MODULES, oem._ROLE_MODULES,
                     oem._GENERIC_READ_MODELS, oem._HGX_READ_MODELS):
        for adapter in registry.values():
            node = device(adapter)
            if not adapter.vm_write_supported:
                with pytest.raises(CapUnsupported):
                    vm.collect(node, "eject", None)
            if not hasattr(adapter, "bios_bf3"):
                with pytest.raises(CapUnsupported):
                    bios.collect(node, "bf3", None)
            if type(adapter).power is Oem.power and type(adapter)._reseat is Oem._reseat:
                with pytest.raises(CapUnsupported):
                    power.collect(node, "reseat", None)
            assert not node.redfish.mock_calls and not node.ipmi.mock_calls


@pytest.mark.parametrize("role", ["nvswitch", "powershelf"])
@pytest.mark.parametrize("adapter", [Oem(), oem.get("dell"), oem.get("smc"), oem.get("inventec")])
def test_no_implicit_nvidia_infrastructure_writes(role, adapter):
    from nodetools_runtime.subjects import eventlog
    node = device(adapter)
    node.role = role
    for operation, action in ((power.collect, "cycle"), (eventlog.collect, "clear")):
        with pytest.raises(CapUnsupported):
            operation(node, action, None)
    assert not node.redfish.mock_calls and not node.ipmi.mock_calls


def test_unknown_compute_has_no_reference_log_or_media_actions():
    from nodetools_runtime.subjects import eventlog
    node = device(oem.get(None))
    for operation, action in ((eventlog.collect, "clear"), (vm.collect, "status"),
                              (vm.collect, "mount"), (bios.collect, "bf3")):
        with pytest.raises(CapUnsupported):
            operation(node, action, None)
    assert not node.redfish.mock_calls and not node.ipmi.mock_calls
