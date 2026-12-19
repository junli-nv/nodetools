from types import SimpleNamespace

import pytest

from nodetools_runtime import cli, oem
from nodetools_runtime.commands import firmware_cli
from nodetools_runtime.core import model, runtime
from nodetools_runtime.oem.vendors.smc.hgx.accounts import BASE


def inventory(tmp_path,vendor):
    path=tmp_path/"inventory.ini"
    path.write_text("[all:vars]\noem="+vendor+"\nplatform=hgx\n"
                    "bmc_username=admin\nbmc_password=fixture\n"
                    "ipmi_bmc_username=admin\nipmi_bmc_password=fixture\n"
                    "[compute]\noffline host=192.0.2.1\n")
    if vendor == "gigabyte":
        path.write_text(path.read_text().replace("platform=hgx\n","platform=hgx\ngpu=b300\n"))
    return path


class Redfish:
    def __init__(self):
        self.rows={};self.writes=[]
    def get(self,path):
        if path==BASE:
            return {"Members":[{"@odata.id":BASE+"/"+key} for key in self.rows]}
        if path.startswith(BASE+"/"):
            return self.rows.get(path.rsplit("/",1)[-1])
        pytest.fail("unexpected Redfish read: "+path)
    def post(self,path,body):
        assert path==BASE
        self.writes.append((path,dict(body)))
        self.rows["8"]=dict(body,Id="8")
        return 201,{}
    def close(self):pass
    def set_deadline(self,*args):pass


def factory(rf,sent):
    def build(host,options,**kwargs):
        ipmi=SimpleNamespace(raw=lambda *args:sent.append(args),
                             set_deadline=lambda *args:None)
        device=model.Device(host,redfish_factory=lambda host:rf,ipmi_factory=lambda host:ipmi)
        device.options=options
        device.odm=oem.for_device(device)
        return device
    return build


@pytest.mark.parametrize("vendor,expected",[
    ("gigabyte",[(0x2E,0x10,0x0A,0x3C,0,0x40,1,0xFF,0xFF)]),
    ("ami",[(0x3A,0x30,1,0),(0x3A,0x30,2,0xFF,100),(0x3A,0x30,6,0)]),
])
@pytest.mark.parametrize("preview",(True,False))
def test_fan_through_cli(tmp_path,monkeypatch,capsys,vendor,expected,preview):
    inv=inventory(tmp_path,vendor);rf=Redfish();sent=[]
    monkeypatch.setattr(runtime,"build_device",factory(rf,sent))
    command=["nodefan","offline","max","-i",str(inv)]
    if preview:command.append("--dry-run")
    assert cli.main(command)==0
    output=capsys.readouterr()
    assert "offline" in output.out
    assert sent==([] if preview else expected)


def test_smc_account_through_cli(tmp_path,monkeypatch,capsys):
    inv=inventory(tmp_path,"smc");rf=Redfish();sent=[]
    monkeypatch.setattr(firmware_cli,"build_device",factory(rf,sent))
    assert cli.main(["nodebmc","offline","account","add","operator","new-secret",
                     "-i",str(inv)])==0
    output=capsys.readouterr()
    assert "created and verified" in output.out
    assert "new-secret" not in output.out+output.err
    assert rf.writes==[(BASE,{"UserName":"operator","Password":"new-secret",
                             "RoleId":"Administrator","Enabled":True,
                             "AccountTypes":["Redfish","IPMI"]})]
    assert not sent



def test_account_batch_preserves_success_when_one_bmc_fails(tmp_path,monkeypatch,capsys):
    from nodetools_runtime.errors import TransportError
    inv=inventory(tmp_path,"smc")
    inv.write_text(inv.read_text()+"offline2 host=192.0.2.2\n")
    success=Redfish()
    failed=Redfish()
    failed.post=lambda *args: (_ for _ in ()).throw(TransportError("fixture BMC rejected write"))
    def build(host,options,**kwargs):
        return factory(success if host.name=="offline" else failed,[])(host,options)
    monkeypatch.setattr(firmware_cli,"build_device",build)
    result=cli.main(["nodebmc","offline,offline2","account","add","operator","new-secret",
                     "--jobs","2","-i",str(inv)])
    output=capsys.readouterr()
    assert result!=0
    assert "offline: Account created and verified" in output.out
    assert "offline2" in output.err and "rejected write" in output.err
    assert "new-secret" not in output.out+output.err
    assert len(success.writes)==1
