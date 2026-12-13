from types import SimpleNamespace

import pytest
from nodetools_runtime import cli, runtime
from test_hpe_dl380_gen11 import ARCHIVE
from nodetools_runtime.redfish_snapshot import load


@pytest.mark.parametrize("command,action", [
    ("nodefan",["max"]),("nodefan",["auto"]),
    ("nodevm",["mount","http://192.0.2.1/probe.iso"]),
    ("nodevm",["eject","http://192.0.2.1/probe.iso"]),
])
def test_unverified_dl380_writes_are_disabled(command,action,monkeypatch,tmp_path):
    class RF:
        def set_deadline(self,deadline):
            pass
        def close(self):
            pass
        def get(self,path):
            pytest.fail("disabled write attempted a device read")
        def patch(self,*args,**kwargs):
            pytest.fail("disabled write submitted PATCH")
        def post(self,*args,**kwargs):
            pytest.fail("disabled write submitted POST")
    monkeypatch.setattr(runtime,"Redfish",lambda *a,**kw:RF())
    monkeypatch.setattr(runtime,"Ipmi",lambda *a,**kw:SimpleNamespace(set_deadline=lambda d:None))
    monkeypatch.setattr(runtime.scan,"load",lambda *a,**kw:None)
    cfg=load(ARCHIVE)["device"]
    inv=tmp_path/"inventory.ini"
    inv.write_text("[compute]\nfixture host=192.0.2.1\n[compute:vars]\n"+
                   "\n".join(k+"="+str(v) for k,v in cfg.items())+"\n")
    assert cli.main([command,"fixture",*action,"-i",str(inv)])==1
