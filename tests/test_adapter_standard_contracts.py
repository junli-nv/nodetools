"""Executable remediation contracts; archive replay remains hardware-scoped."""
from inventory_fixtures import DEFAULTS
from types import SimpleNamespace

from nodetools_runtime.commands import context
import pytest

from nodetools_runtime.core import model
from nodetools_runtime import oem
from nodetools_runtime.audit import redfish_snapshot
from nodetools_runtime.errors import AuthError, CapUnsupported, TransportError, TransportTimeout
from nodetools_runtime.core.inventory import Host
from nodetools_runtime.oem.base import Oem
from nodetools_runtime.oem.redfish import ReadOnlyCompute
from nodetools_runtime.subjects import power
from test_subjects import FakeIpmi, _device
from test_published_redfish_archives import MANIFESTS


@pytest.mark.parametrize("key", list(oem._PLATFORM_MODULES))
def test_registered_platform_adapter_keeps_vendor_identity(key):
    expected=key[1]
    assert oem._PLATFORM_MODULES[key].name in (
        {expected,"gb200"} if expected=="nvidia" else {expected})


@pytest.mark.parametrize("key", list(oem._ROLE_MODULES))
def test_registered_role_adapter_keeps_vendor_identity(key):
    assert oem._ROLE_MODULES[key].name==key[0]


ARCHIVES=[
    (directory,sample)
    for directory,manifest in MANIFESTS.items()
    for sample in manifest["samples"]
    if sample["model"] in ("SYS-822GS-NB3RT","KR9288-X3-A0-F0-01")
]


@pytest.mark.parametrize("directory,sample",ARCHIVES,ids=lambda x: x["file"] if isinstance(x,dict) else x.name)
def test_archived_hgx_model_uses_same_adapter_for_reads_and_controls(directory,sample):
    snapshot=redfish_snapshot.load(directory/sample["file"])
    config=dict(snapshot["device"])
    config["system_model"]=sample["model"]
    expected=oem._HGX_READ_MODELS[(config["oem"],sample["model"].upper())]
    device=model.Device(Host("snapshot","snapshot",config,[config["role"]]))
    assert oem.for_device(device,configured_read=True) is expected
    assert oem.for_device(device,configured_read=False) is expected
    assert oem.for_device(device,"fan") is expected


@pytest.mark.parametrize("subject,action",[
    ("bootorder","pxe"),("bootorder","set"),("macs","set"),("vm","insert"),("vm","eject")
])
def test_readonly_adapter_rejects_controls_before_transport(subject,action):
    calls=[]
    rf=SimpleNamespace(get=lambda path: calls.append(path) or {})
    device=_device(redfish=rf,odm=ReadOnlyCompute())
    with pytest.raises(CapUnsupported):
        fn=getattr(device.odm,subject)
        fn(device,action,None) if subject=="vm" else fn(device,action)
    assert not calls


@pytest.mark.parametrize("adapter",[
    value for registry in (oem._PLATFORM_MODULES,oem._GENERIC_READ_MODELS)
    for value in registry.values()
    if isinstance(value,ReadOnlyCompute) and not value.fan_profile
       and type(value).fan_control is Oem.fan_control
],ids=lambda x:type(x).__name__)
def test_readonly_adapter_does_not_advertise_unimplemented_fan_controls(adapter):
    assert adapter.fan_actions==()


@pytest.mark.parametrize("error",[
    AuthError("denied"),TransportTimeout("timeout"),TransportError("offline"),RuntimeError("unavailable")
],ids=lambda x:type(x).__name__)
@pytest.mark.parametrize("action",["status","on","off"])
def test_ipmi_power_failure_is_not_successful_na(error,action):
    class Broken(FakeIpmi):
        def power(self,action):
            raise error
    with pytest.raises(TransportError) as caught:
        power.collect(_device(ipmi=Broken()),action,None)
    if isinstance(error,TransportError):
        assert caught.value is error


@pytest.mark.parametrize("vendor,product",[
    ("smc","UNRECOGNIZED"),("kaytus","KR9288-X3-OTHER")
])
def test_unrecognized_model_does_not_gain_verified_hgx_adapter(vendor,product):
    device=model.Device(Host("fixture","192.0.2.1",
        {"platform":"hgx","oem":vendor,"generation":"b300","system_model":product},["compute"]))
    assert oem.hgx_read_adapter(device) is None


@pytest.mark.parametrize("vendor",["smc","wiwynn","aivres","kaytus"])
def test_vendor_identity_preserves_configured_read_discovery(vendor):
    from nodetools_runtime import cli
    from nodetools_runtime.core import runtime
    from nodetools_runtime.commands.arguments import parse_args
    host=Host("fixture","192.0.2.1",
              {"platform":"nvl","oem":vendor,"generation":"gb200"},["compute"])
    options=context.Options(parse_args(["nodepower","fixture"]))
    options.action=None
    assert runtime.InfoRunner("power",options)._needs_profile(host)


def test_cli_power_failure_isolated_and_transports_closed(monkeypatch,tmp_path,capsys):
    from nodetools_runtime import cli
    from nodetools_runtime.core import runtime
    from test_subjects import FakeRedfish
    closed=[]
    class RF(FakeRedfish):
        def __init__(self,address,*args,**kwargs):
            super().__init__(); self.address=address
        def close(self):
            closed.append(self.address)
    class IPMI(FakeIpmi):
        def __init__(self,address,*args,**kwargs):
            super().__init__(); self.address=address
        def set_deadline(self,deadline):
            self.deadline=deadline
        def power(self,action):
            if self.address=="192.0.2.2": raise AuthError("test authentication denied")
            return super().power(action)
    monkeypatch.setattr(runtime,"Redfish",RF)
    monkeypatch.setattr(runtime,"Ipmi",IPMI)
    monkeypatch.setattr(runtime.scan,"load",lambda *a,**k:None)
    inventory=tmp_path/"nodes.ini"
    inventory.write_text(DEFAULTS + "[compute]\nfixture1 host=192.0.2.1\nfixture2 host=192.0.2.2\n"
        "[compute:vars]\nplatform=nvl\ngpu=gb200\nrole=compute\noem=nvidia\n"
        "bmc_username=example\nbmc_password=not-a-secret\n")
    assert cli.main(["nodepower","fixture[1-2]","status","-i",str(inventory),"--jobs","2"])==1
    output=capsys.readouterr().out
    assert "fixture1: On" in output
    assert "fixture2: ERROR" in output and "test authentication denied" in output
    assert "fixture2: N/A" not in output
    assert set(closed)=={"192.0.2.1","192.0.2.2"}
