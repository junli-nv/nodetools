"""Offline legacy-source equivalence for missing read subflows."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime import cli, model, oem, runtime, subjects
from nodetools_runtime.caps import fan, monitor
from nodetools_runtime.errors import NodetoolsError, TransportError
from nodetools_runtime.inventory import Host

RECORDS=json.loads((Path(__file__).parent/"fixtures/hgx_bmc_mac_baseline.json").read_text())["records"]


class RF:
    def __init__(self,data):
        self.data=data;self.requests=[];self.writes=[];self.read_error=None
    def get(self,path):
        self.requests.append(path)
        return deepcopy(self.data.get(path))
    def post(self,path,body):
        self.writes.append((path,body))
        return 204,None


def node(vendor,rf,**variables):
    device=model.Device(Host("offline","192.0.2.1",
        {"oem":vendor,"platform":"hgx","gpu":"b300",**variables},["compute"]))
    device.redfish=rf
    device.ipmi=Mock()
    device.odm=oem.for_device(device)
    return device


@pytest.mark.parametrize("record",RECORDS,ids=lambda row:row["oem"])
@pytest.mark.parametrize("selected",(None,"SelectedBMC"))
def test_bmc_macs_uses_exact_legacy_or_explicit_manager(record,selected):
    base=record["collection"] if selected is None else "/redfish/v1/Managers/SelectedBMC/EthernetInterfaces"
    child=base+"/eth0"
    rf=RF({base:{"Members":[{"@odata.id":child}],"Members@odata.count":1},
           child:{"Id":"eth0","MACAddress":"02:00:00:00:00:01"}})
    device=node(record["oem"],rf,**({"manager_id":selected} if selected else {}))
    assert subjects.macs(device,"bmc",None)==["offline: eth0\t02:00:00:00:00:01"]
    assert rf.requests==[base,child]
    assert not rf.writes and not device.ipmi.mock_calls


def test_bmc_mac_pagination_is_complete_and_invalid_rows_fail():
    base="/redfish/v1/Managers/1/EthernetInterfaces"
    rf=RF({
        base:{"Members":[{"@odata.id":base+"/a"}],"Members@odata.count":2,
              "Members@odata.nextLink":base+"?$skip=1"},
        base+"/a":{"Id":"a","MACAddress":"02:00:00:00:00:01"},
        base+"?$skip=1":{"Members":[{"@odata.id":base+"/b"}],"Members@odata.count":2},
        base+"/b":{"Id":"b","MACAddress":"02:00:00:00:00:02"},
    })
    device=node("smc",rf)
    assert len(subjects.macs(device,"bmc",None))==2
    assert rf.requests==[base,base+"/a",base+"?$skip=1",base+"/b"]
    rf.data[base+"/b"]["MACAddress"]=None
    with pytest.raises(TransportError,match="invalid BMC MAC"):
        subjects.macs(device,"bmc",None)


@pytest.mark.parametrize("vendor",("dell","lenovo"))
def test_unimplemented_bmc_mac_has_no_guessed_requests(vendor):
    rf=RF({});device=node(vendor,rf)
    with pytest.raises(NodetoolsError):
        subjects.macs(device,"bmc",None)
    assert not rf.requests and not rf.writes


def test_kaytus_uses_aivres_bmc_reader():
    base="/redfish/v1/Managers/1/EthernetInterfaces"
    rf=RF({base:{"Members":[{"@odata.id":base+"/eth0"}]},
           base+"/eth0":{"Id":"eth0","MACAddress":"02:00:00:00:00:01"}})
    assert "02:00" in subjects.macs(node("kaytus",rf),"bmc",None)[0]


@pytest.mark.parametrize("record",RECORDS,ids=lambda row:row["oem"])
def test_bmc_action_through_real_cli(tmp_path,monkeypatch,capsys,record):
    path=tmp_path/"inventory.ini"
    path.write_text("[all:vars]\noem="+record["oem"]+"\nplatform=hgx\n"+
                    "bmc_username=fixture\nbmc_password=fixture\n"+
                    "ipmi_bmc_username=fixture\nipmi_bmc_password=fixture\n"+
                    "[compute]\noffline host=192.0.2.1\n")
    base=record["collection"]
    rf=RF({base:{"Members":[{"@odata.id":base+"/eth0"}]},
           base+"/eth0":{"Id":"eth0","MACAddress":"02:00:00:00:00:01"}})
    rf.set_deadline=lambda *args:None
    rf.close=lambda:None
    monkeypatch.setattr(runtime,"Redfish",lambda *args,**kwargs:rf)
    monkeypatch.setattr(runtime,"Ipmi",lambda *args,**kwargs:Mock())
    assert cli.main(["nodemacs","offline","bmc","-i",str(path)])==0
    assert "02:00:00:00:00:01" in capsys.readouterr().out
    assert rf.requests==[base,base+"/eth0"]


def test_gigabyte_gb300_fan_check_uses_host_manager_chassis():
    manager="/redfish/v1/Managers"
    base="/redfish/v1/Chassis/BMC_0/ThermalSubsystem/Fans"
    rf=RF({manager:{"Members":[{"@odata.id":manager+"/HGX_BMC_0"},{"@odata.id":manager+"/BMC_0"}]},
           base:{"Members":[{"@odata.id":base+"/1"},{"@odata.id":base+"/2"}]},
           base+"/1":{"Id":"1","Name":"Fan1","SpeedPercent":{"SpeedRPM":0},"Status":{"Health":"Critical"}},
           base+"/2":{"Id":"2","Name":"Fan2","SpeedPercent":{"SpeedRPM":10000},"Status":{"Health":"OK"}}})
    device=node("gigabyte",rf,platform="nvl",gpu="gb300")
    rows=fan.collect(device)
    assert [row["value"] for row in rows]==[0,10000]
    assert rf.requests==[manager,base+"?$expand=.",base,base+"/1",base+"/2"]
    device.ipmi.run.assert_not_called()


@pytest.mark.parametrize("watts",(0,1500.5))
def test_gigabyte_legacy_sys_power_fallback(watts):
    rf=RF({"/redfish/v1/Chassis/1/Power":{"PowerControl":[]}})
    device=node("gigabyte",rf)
    device.ipmi.run.return_value="Sensor Reading        : "+str(watts)+" Watts\n"
    result=monitor._power(device)
    assert result[0]["value"]==watts and not result[0]["estimated"]
    assert rf.requests==["/redfish/v1/Chassis/1/Power"]
    device.ipmi.run.assert_called_once_with("sdr","get","SYS_POWER")


@pytest.mark.parametrize("average",(False,True))
def test_gigabyte_redfish_zero_prevents_ipmi_fallback(average):
    item={"MemberId":"0","Name":"Total_Power","Status":{"Health":"OK"}}
    item.update({"PowerMetrics":{"AverageConsumedWatts":0}} if average else {"PowerConsumedWatts":0})
    rf=RF({"/redfish/v1/Chassis/1/Power":{"PowerControl":[item]}})
    device=node("gigabyte",rf)
    assert monitor._power(device)[0]["value"]==0
    device.ipmi.run.assert_not_called()


@pytest.mark.parametrize("field",("system_id","manager_id","chassis_id"))
def test_gigabyte_scoped_target_never_uses_host_ipmi(field):
    device=node("gigabyte",RF({}),**{field:"Selected"})
    assert device.odm.monitor_power_fallback(device)==[]
    device.ipmi.run.assert_not_called()


@pytest.mark.parametrize("text",("Sensor Reading : na Watts","Sensor Reading : 10 Amps","Sensor Reading : -1 Watts"))
def test_invalid_sys_power_is_missing(text):
    device=node("gigabyte",RF({}))
    device.ipmi.run.return_value=text
    assert device.odm.monitor_power_fallback(device)==[]


def test_gigabyte_bios_boot_and_host_mac_honor_selected_system():
    system="/redfish/v1/Systems/Selected"
    rf=RF({system:{"Boot":{"BootOrder":["Boot0002"]}},
           system+"/Bios":{"Attributes":{"CPU_Mode":"Default"}},
           system+"/BootOptions":{"Members":[{"Id":"0002","DisplayName":"PXE IPv4","UefiDevicePath":"network"}]},
           system+"/EthernetInterfaces":{"Members":[{"@odata.id":system+"/EthernetInterfaces/eth0"}]},
           system+"/EthernetInterfaces/eth0":{"Id":"eth0","MACAddress":"02:00:00:00:00:01","UefiDevicePath":"network"}})
    device=node("gigabyte",rf,system_id="Selected")
    assert "CPU_Mode=Default" in device.odm.bios(device,None)[0]
    assert "PXE IPv4" in device.odm.bootorder(device,None)[0]
    assert "02:00:00:00:00:01" in device.odm.macs(device,None)[0]
    assert all(path.startswith(system) for path in rf.requests)
    assert not any("?$select" in path for path in rf.requests)


def test_gigabyte_selected_log_clear_cannot_clear_host_ipmi():
    base="/redfish/v1/Managers/Selected/LogServices/SEL"
    device=node("gigabyte",RF({}),manager_id="Selected")
    device.odm.eventlog(device,"clear")
    assert device.redfish.writes==[(base+"/Actions/LogService.ClearLog",{})]
    device.ipmi.run.assert_not_called()



def test_gigabyte_legacy_inlet_name_is_preserved():
    path="/redfish/v1/Chassis/1/Thermal"
    rf=RF({path:{"Temperatures":[{"MemberId":"0","Name":"MB_TEMP_INLET","ReadingCelsius":21,
                                 "Status":{"Health":"OK"}}]}})
    device=node("gigabyte",rf)
    assert monitor._inlet(device)[0]["value"]==21
    assert rf.requests==[path]


def test_gigabyte_expanded_fans_need_no_member_requests():
    base="/redfish/v1/Chassis/BMC_0/ThermalSubsystem/Fans"
    rf=RF({base+"?$expand=.":{"Members":[
        {"@odata.id":base+"/1","Id":"1","Name":"Fan1","SpeedPercent":{"SpeedRPM":0},"Status":{"Health":"Critical"}},
        {"@odata.id":base+"/2","Id":"2","Name":"Fan2","SpeedPercent":{"SpeedRPM":10000},"Status":{"Health":"OK"}}],
        "Members@odata.count":2}})
    device=node("gigabyte",rf,platform="nvl",gpu="gb300",manager_id="BMC_0")
    assert [r["value"] for r in fan.collect(device)]==[0,10000]
    assert rf.requests==[base+"?$expand=."]



@pytest.mark.parametrize("text,expected",(
    ("Sensor Reading : 1500.0 (+/- 0) Watts",1500),
    ("Sensor Reading : 0 (+/- 0.000) Watts",0),
    ("Sensor Reading : 1.5e3 (+/- 0.0) Watts",1500),
))
def test_sys_power_accepts_uncertainty_and_exponent(text,expected):
    device=node("gigabyte",RF({}))
    device.ipmi.run.return_value=text
    assert device.odm.monitor_power_fallback(device)[0]["value"]==expected
