"""Mount preparation contracts, independent of a particular hardware claim."""
from types import SimpleNamespace

import pytest

from nodetools_runtime import oem
from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.subjects import vm
from test_subjects import FakeRedfish, Opts, _ami_vm_data, _device


@pytest.mark.parametrize("vendor,manager", [("gb200","BMC_0"),("compal","BMC"),("netweb","BMC_0")])
@pytest.mark.parametrize("action", ["mount","insert"])
@pytest.mark.parametrize("initial,confirmed", [("Enabled",True),("Disabled",True),("Disabled",False),("Unknown",False)])
def test_ami_prepare_gates_mount(vendor, manager, action, initial, confirmed, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda *_: None)
    rf=FakeRedfish(_ami_vm_data(manager))
    parent=rf.data["/redfish/v1/Managers/"+manager]
    state=parent["Oem"]["Ami"]["VirtualMedia"]
    state["RMediaStatus"]=initial
    events=[]
    original=rf.post
    def post(path, body):
        events.append(path)
        if path.endswith("EnableRMedia") and confirmed:
            state["RMediaStatus"]="Enabled"
        return original(path,body)
    rf.post=post
    device=_device(redfish=rf,odm=oem.get(vendor))
    if initial=="Unknown":
        with pytest.raises(CapUnsupported):
            vm.collect(device,action,Opts(image="smb://images.example.test/a.iso"))
        assert not events
    elif not confirmed:
        with pytest.raises(TransportError):
            vm.collect(device,action,Opts(image="smb://images.example.test/a.iso"))
        assert events and not any(p.endswith("InsertMedia") for p in events)
    else:
        vm.collect(device,action,Opts(image="smb://images.example.test/a.iso"))
        assert events[-1].endswith("InsertMedia")
        assert len(events)==(1 if initial=="Enabled" else 2)


@pytest.mark.parametrize("vendor", ["smc","aivres","wistron"])
def test_service_without_toggle_requires_live_resource(vendor):
    rf=FakeRedfish()
    with pytest.raises((CapUnsupported,TransportError)):
        vm.collect(_device(redfish=rf,odm=oem.get(vendor)),"mount",
                   Opts(image={"smc":"http://h/a.iso","aivres":"nfs://h/a.iso","wistron":"smb://h/a.iso"}[vendor]))
    assert not rf.posts


def test_shared_dispatch_calls_prepare_before_every_mount_step():
    events=[]
    class Adapter:
        vm_write_supported=True
        vm_protocols=("nfs",)
        vm_mount_steps=("enable","mount","insert")
        def vm_prepare(self,device,options):
            events.append("prepare")
            return ["ready"]
        def vm(self,device,action,options):
            events.append(action)
            return [action]
    device=SimpleNamespace(odm=Adapter())
    assert vm.collect(device,"mount",Opts(image="nfs://h/a.iso"))==["ready","mount","insert"]
    assert events==["prepare","mount","insert"]


def test_concrete_models_do_not_inherit_other_concrete_models():
    from nodetools_runtime.oem.vendors.hpe.generic.dl325_gen10_plus import HpeDl325
    from nodetools_runtime.oem.vendors.hpe.generic.dl380_gen11 import HpeDl380Gen11
    from nodetools_runtime.oem.vendors.aivres.hgx.models import Aivres
    from nodetools_runtime.oem.vendors.kaytus.hgx.kr9288_x3 import KaytusKr9288
    from nodetools_runtime.oem.vendors.smc.hgx.models import Smc
    from nodetools_runtime.oem.vendors.smc.hgx.b300 import SmcB300
    from nodetools_runtime.oem.vendors.wistron.nvl.common import Wistron
    from nodetools_runtime.oem.vendors.wistron.nvl.gb300.compute_tray import WistronGb300
    for child,parent in [(HpeDl380Gen11,HpeDl325),(KaytusKr9288,Aivres),(SmcB300,Smc),(WistronGb300,Wistron)]:
        assert not issubclass(child,parent)
    for a,b in [
        (("nvl","hpe","compute","gb200"),("nvl","hpe","compute","gb300")),
    ]:
        assert type(oem._PLATFORM_MODULES[a]) is not type(oem._PLATFORM_MODULES[b])
