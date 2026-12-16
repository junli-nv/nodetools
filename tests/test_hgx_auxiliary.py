from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime import oem
from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.subjects import management
from nodetools_runtime.oem.vendors.compal.hgx import sel


def test_compal_web_sel_preserves_pagination_completeness():
    def request(path):
        if "LASTEVENTID=0" in path:return [{"id":n} for n in range(1,501)]
        if "LASTEVENTID=500" in path:return [{"id":501}]
        if "EVENTID=501" in path:return [{"id":n} for n in range(251,502)]
        if "EVENTID=250" in path:return [{"id":n} for n in range(1,251)]
        pytest.fail("unexpected Web SEL request: "+path)
    assert [row["id"] for row in sel.fetch(SimpleNamespace(request=request))]==list(range(1,502))


def test_compal_web_sel_rejects_missing_records():
    def request(path):
        if "LASTEVENTID" in path:
            return [{"id":1},{"id":2}]
        return [{"id":2}] if path.endswith("EVENTID=2") else []
    with pytest.raises(RuntimeError,match="Incomplete snapshot"):
        sel.fetch(SimpleNamespace(request=request))


def test_compal_default_log_uses_own_web_backend(monkeypatch):
    adapter=oem.get("compal")
    reader=Mock(return_value=["full web event"])
    monkeypatch.setattr(sel,"read",reader)
    device=SimpleNamespace(name="offline")
    assert adapter.eventlog(device,"status")==["offline: full web event"]
    reader.assert_called_once_with(device)


def test_dgx_metric_report_skips_excluded_member_before_get():
    root="/redfish/v1/TelemetryService/MetricReports"
    path=root+"/HGX_Thermals"
    resources={
        root:{"Members":[{"@odata.id":path},{"@odata.id":root+"/NvidiaNMMetrics_0"}]},
        path:{"MetricValues":[{"Timestamp":"now","MetricProperty":"/reading","MetricValue":0}]},
    }
    getter=Mock(side_effect=resources.get)
    device=SimpleNamespace(name="offline",redfish=SimpleNamespace(get=getter))
    assert oem.get("dgx").sensor_report(device)==["offline: HGX_Thermals now /reading 0"]
    assert [call.args[0] for call in getter.call_args_list]==[root,path]


def test_compal_hgx_full_power_cycle():
    path="/redfish/v1/Systems/Self"
    target=path+"/Actions/ComputerSystem.Reset"
    data={"Actions":{"#ComputerSystem.Reset":{
        "target":target,"ResetType@Redfish.AllowableValues":["FullPowerCycle"]}}}
    rf=SimpleNamespace(get=Mock(return_value=data),post=Mock(return_value=(204,None)))
    device=SimpleNamespace(name="offline",role="compute",vars={"platform":"hgx","oem":"compal"},redfish=rf)
    assert "FullPowerCycle" in oem.get("compal").power(device,"reseat")[0]
    rf.post.assert_called_once_with(target,{"ResetType":"FullPowerCycle"})


def test_explicit_manager_force_restart_does_not_touch_host_bmc():
    path="/redfish/v1/Managers/HGX_BMC"
    target=path+"/Actions/Manager.Reset"
    data={"Actions":{"#Manager.Reset":{"target":target,
          "ResetType@Redfish.AllowableValues":["GracefulRestart","ForceRestart"]}}}
    rf=SimpleNamespace(get=Mock(return_value=data),post=Mock(return_value=(204,None)))
    device=SimpleNamespace(vars={"manager_id":"HGX_BMC"},redfish=rf,ipmi=Mock())
    assert management.bmc(device,"reset",reset_type="ForceRestart")==["BMC reset accepted"]
    rf.get.assert_called_once_with(path)
    rf.post.assert_called_once_with(target,{"ResetType":"ForceRestart"})
    assert not device.ipmi.mock_calls


def test_explicit_manager_never_falls_back_to_host_ipmi_for_reset():
    rf=SimpleNamespace(get=Mock(return_value={"Id":"HGX_BMC"}))
    device=SimpleNamespace(vars={"manager_id":"HGX_BMC"},redfish=rf,ipmi=Mock())
    with pytest.raises(CapUnsupported,match="Manager.Reset"):
        management.bmc(device,"reset")
    assert not device.ipmi.mock_calls



def test_dgx_graceful_shutdown_is_distinct_from_force_off():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from nodetools_runtime import oem
    from nodetools_runtime.subjects import power
    path = "/redfish/v1/Systems/DGX"
    rf = Mock()
    rf.get.return_value = {
        "Actions": {"#ComputerSystem.Reset": {
            "target": path + "/Actions/ComputerSystem.Reset",
            "ResetType@Redfish.AllowableValues": ["GracefulShutdown", "ForceOff"]}}}
    rf.post.return_value = (204, None)
    device = SimpleNamespace(name="offline", role="compute", vars={"platform":"hgx","oem":"dgx"},
                             odm=oem.get("dgx"), redfish=rf)
    for action, expected in (("shutdown","GracefulShutdown"),("off","ForceOff")):
        power.collect(device, action, SimpleNamespace(backend="redfish"))
        assert rf.post.call_args.args == (path + "/Actions/ComputerSystem.Reset", {"ResetType":expected})
    assert all(call.args[0] == path for call in rf.get.call_args_list)


def test_ipmi_shutdown_uses_soft_without_retry(monkeypatch):
    from unittest.mock import Mock
    from nodetools_runtime.transport.ipmi import Ipmi
    client = Ipmi("192.0.2.1","admin","fixture",tool="ipmitool")
    client._run = Mock(return_value="")
    client.power("shutdown")
    client._run.assert_called_once_with(["power","soft"])
