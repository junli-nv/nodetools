"""Offline legacy-source equivalence for missing read subflows."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime import cli, oem, subjects
from nodetools_runtime.core import model, runtime
from nodetools_runtime.caps import fan, monitor
from nodetools_runtime.errors import NodetoolsError, TransportError
from nodetools_runtime.core.inventory import Host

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
    manager="/redfish/v1/Managers/1/EthernetInterfaces"
    rf.data[manager]={"Members":[]}
    assert "02:00:00:00:00:01" in device.odm.macs(device,None)[0]
    assert all(path.startswith(system) or path == manager for path in rf.requests)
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
