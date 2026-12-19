"""Synthetic standard-schema examples, not captured Gigabyte hardware."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime import cli
from nodetools_runtime.core import runtime
from nodetools_runtime.caps import fan, inlet, psu, temp
from nodetools_runtime.oem.vendors.gigabyte.hgx.models.b300 import GigabyteB300

MANUAL="https://download.gigabyte.com/FileList/Manual/server_manual_redfish_v1.11.0.pdf"
THERMAL="/redfish/v1/Chassis/1/Thermal"
POWER="/redfish/v1/Chassis/1/Power"
FW="/redfish/v1/UpdateService/FirmwareInventory"


def responses():
    data={
        "/redfish/v1":{"Vendor":"GIGABYTE"},
        "/redfish/v1/":{"UpdateService":{"@odata.id":"/redfish/v1/UpdateService"}},
        "/redfish/v1/Systems":{"Members":[{"@odata.id":"/redfish/v1/Systems/1"}]},
        "/redfish/v1/Systems/1":{"Id":"1","Manufacturer":"GIGABYTE","Model":"Synthetic B300","BiosVersion":"BIOS-fixture"},
        "/redfish/v1/Managers":{"Members":[{"@odata.id":"/redfish/v1/Managers/1"}]},
        "/redfish/v1/Managers/1":{"Id":"1","Manufacturer":"GIGABYTE","FirmwareVersion":"BMC-fixture"},
        "/redfish/v1/UpdateService":{"FirmwareInventory":{"@odata.id":FW}},
        THERMAL:{
            "Temperatures":[{"MemberId":"inlet","Name":"Inlet","ReadingCelsius":0,"Status":{"Health":"OK"}},
                            {"MemberId":"cpu","Name":"CPU Temp","ReadingCelsius":41,"Status":{"Health":"OK"}}],
            "Fans":[{"MemberId":"fan0","Name":"Fan0","Reading":0,"ReadingUnits":"RPM","Status":{"Health":"Critical"}},
                    {"MemberId":"fan1","Name":"Fan1","Reading":12000,"ReadingUnits":"RPM","Status":{"Health":"OK"}}]},
        POWER:{"PowerControl":[{"MemberId":"0","PowerConsumedWatts":0}],
               "PowerSupplies":[{"MemberId":"0","Name":"PSU0","PowerInputWatts":0,
                    "LastPowerOutputWatts":0,"Status":{"Health":"Critical"}},
                   {"MemberId":"1","Name":"PSU1","PowerInputWatts":500,
                    "LastPowerOutputWatts":470,"Status":{"Health":"OK"}}]},
    }
    members=[]
    for kind in ("BIOS","BMC","GPU","NIC"):
        path=FW+"/"+kind
        members.append({"@odata.id":path})
        data[path]={"Id":kind,"Name":kind,"Version":kind+"-fixture"}
    data[FW]={"Members":members,"Members@odata.count":len(members)}
    return data


def test_manual_sensor_parsers_preserve_zero_values_and_health():
    data=responses()
    rf=Mock()
    rf.get.side_effect=lambda path:data.get(path)
    device=SimpleNamespace(name="offline",vars={},odm=GigabyteB300(),redfish=rf,profile=None)
    fans=fan._from_thermal(device,("1",))
    temperatures=temp._from_thermal(device,("1",))
    supplies=psu._from_power_supplies(device,("1","legacy"))
    assert [(r["value"],r["health"]) for r in fans]==[(0,"Critical"),(12000,"OK")]
    assert [r["value"] for r in temperatures]==[0,41]
    assert len(supplies)==2 and supplies[0]["input_watts"]==0
    assert supplies[0]["output_watts"]==0
    assert inlet.collect(device)[0]["value"]==0
    rf.post.assert_not_called()
    rf.patch.assert_not_called()


def test_firmware_cli_keeps_every_reported_component(tmp_path,monkeypatch,capsys):
    inv=tmp_path/"inventory.ini"
    inv.write_text("[all:vars]\noem=gigabyte\nplatform=hgx\ngpu=b300\n"+
                   "bmc_username=fixture\nbmc_password=fixture\n"+
                   "ipmi_bmc_username=fixture\nipmi_bmc_password=fixture\n"+
                   "[compute]\noffline host=192.0.2.1\n")
    data=responses()
    rf=Mock()
    rf.get.side_effect=lambda path:data.get(path)
    rf.read_error=None
    monkeypatch.setattr(runtime,"Redfish",lambda *args,**kwargs:rf)
    monkeypatch.setattr(runtime,"Ipmi",lambda *args,**kwargs:Mock())
    assert cli.main(["nodefw","offline","show","-i",str(inv)])==0
    output=capsys.readouterr()
    for component in ("BIOS","BMC","GPU","NIC"):
        assert component+"-fixture" in output.out
    assert not output.err
    rf.post.assert_not_called()
    rf.patch.assert_not_called()
    rf.close.assert_called_once()
