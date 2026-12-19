"""Gigabyte B300 RD procedure and corrected GB300 legacy fan scope."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime import cli, oem
from nodetools_runtime.core import model, runtime
from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.core.inventory import Host
from nodetools_runtime.oem.vendors.gigabyte.hgx.models.b300 import GigabyteB300
from nodetools_runtime.oem.vendors.gigabyte.nvl.gb300.compute_tray import GigabyteGb300
from nodetools_runtime.oem.vendors.nvidia.nvl.common import NvidiaNvl

RECORDS=json.loads((Path(__file__).parent/"fixtures/gigabyte_fan_commands.json").read_text())["records"]


def node(platform,gpu,role="compute"):
    return model.Device(Host("offline","192.0.2.1",
        {"platform":platform,"gpu":gpu,"oem":"gigabyte"},[role]))


@pytest.mark.parametrize("record",RECORDS,ids=lambda row:row["gpu"])
@pytest.mark.parametrize("action",("auto","max"))
def test_profile_execution_preview_and_retries(record,action):
    device=node(record["platform"],record["gpu"])
    device.odm=oem.for_device(device)
    expected_type=GigabyteB300 if record["gpu"]=="b300" else GigabyteGb300
    assert type(device.odm) is expected_type
    sent=[]
    device.ipmi=SimpleNamespace(raw=lambda *row:sent.append(list(row)))
    plan=runtime.Runner("fan",SimpleNamespace(action=action,fan_dry_run=True))._control(device,device.odm)
    assert sent==[]
    assert len(plan)==1
    expected=record["actions"][action]
    assert plan[0].endswith("ipmitool raw "+" ".join(f"0x{x:02x}" for x in expected[0]))
    device.odm.fan_control(device,action)
    assert sent==expected
    assert (device.ipmi.retry_interval,device.ipmi.retries)==(8,1)


@pytest.mark.parametrize("platform,gpu",[
    ("hgx","unknown"),("hgx","b200"),("hgx","gb300"),
    ("nvl","gb200"),("nvl","b300"),("generic","b300")])
def test_other_platforms_do_not_inherit_fan_writes(platform,gpu):
    device=node(platform,gpu)
    adapter=oem.for_device(device)
    device.ipmi=Mock()
    assert adapter.fan_control_profile() is None
    with pytest.raises(CapUnsupported):
        adapter.fan_control(device,"max")
    device.ipmi.raw.assert_not_called()


@pytest.mark.parametrize("role",("nvswitch","powershelf"))
def test_gb300_compute_does_not_register_other_roles(role):
    device=node("nvl","gb300",role)
    assert oem.for_device(device) is oem._DISCOVERED_INFRA
    assert oem.nvl_registration(oem.VENDORS,"gigabyte","gb300",role)[0] is None


def test_gb300_reuses_reference_compute_behavior_with_own_fan_profile():
    adapter=GigabyteGb300()
    for method in ("bios","bios_bf3","macs","bootorder","eventlog","firmware_inventory","power","vm"):
        assert getattr(type(adapter),method) is getattr(NvidiaNvl,method)
    assert adapter.fan_control_profile() is not NvidiaNvl().fan_control_profile()
    assert adapter.legacy_infrastructure is False


@pytest.mark.parametrize("record",RECORDS,ids=lambda row:row["gpu"])
def test_failure_is_not_retried_or_reported_as_success(record):
    device=node(record["platform"],record["gpu"])
    adapter=oem.for_device(device)
    device.ipmi=Mock()
    device.ipmi.raw.side_effect=TransportError("fixture rejected command")
    with pytest.raises(TransportError,match="step 1/1 failed"):
        adapter.fan_control(device,"max")
    device.ipmi.raw.assert_called_once()


@pytest.mark.parametrize("record",RECORDS,ids=lambda row:row["gpu"])
@pytest.mark.parametrize("preview",(False,True))
def test_actual_cli_with_transport_mocks(tmp_path,monkeypatch,capsys,record,preview):
    inv=tmp_path/"inventory.ini"
    inv.write_text("[all:vars]\noem=gigabyte\nplatform="+record["platform"]+
        "\ngpu="+record["gpu"]+"\nrole=compute\nbmc_username=fixture\nbmc_password=fixture\n"+
        "ipmi_bmc_username=fixture\nipmi_bmc_password=fixture\n"+
        "[compute]\noffline host=192.0.2.1\n")
    rf=Mock()
    identity_paths = [
        "/redfish/v1", "/redfish/v1/Managers", "/redfish/v1/Managers/1",
        "/redfish/v1/Systems", "/redfish/v1/Systems/1",
    ]
    identity = {
        identity_paths[0]: {"Vendor":"GIGABYTE"},
        identity_paths[1]: {"Members":[{"@odata.id":identity_paths[2]}]},
        identity_paths[2]: {"Manufacturer":"GIGABYTE","Model":"Fixture BMC","FirmwareVersion":"fixture"},
        identity_paths[3]: {"Members":[{"@odata.id":identity_paths[4]}]},
        identity_paths[4]: {"Manufacturer":"GIGABYTE","Model":record["gpu"].upper(),"BiosVersion":"fixture"},
    }
    def get(path):
        assert path in identity, path
        return identity[path]
    rf.get.side_effect=get
    ipmi=Mock()
    monkeypatch.setattr(runtime,"Redfish",lambda *args,**kwargs:rf)
    monkeypatch.setattr(runtime,"Ipmi",lambda *args,**kwargs:ipmi)
    command=["nodefan","offline","max","-i",str(inv)]
    if preview:command.append("--dry-run")
    assert cli.main(command)==0
    output=capsys.readouterr()
    assert "offline" in output.out
    assert ipmi.raw.call_count==(0 if preview else 1)
    if not preview:
        assert ipmi.raw.call_args.args==tuple(record["actions"]["max"][0])
    assert [call.args[0] for call in rf.get.call_args_list]==identity_paths
    rf.close.assert_called_once()



def test_gb300_bios_path_uses_reference_default_and_explicit_selector():
    device=node("nvl","gb300")
    adapter=oem.for_device(device)
    device.odm=adapter
    assert adapter.bios_path(device)=="/redfish/v1/Systems/System_0/Bios"
    device.vars["system_id"]="OEM-Tray"
    assert adapter.bios_path(device)=="/redfish/v1/Systems/OEM-Tray/Bios"


def test_b300_does_not_claim_new_fixed_read_certification():
    device=node("hgx","b300")
    assert oem.for_device(device).inventory_fixed_caps==()
