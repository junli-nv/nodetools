import copy
from types import SimpleNamespace

import pytest
from nodetools_runtime import cli, redfish_snapshot, runtime
from test_hpe_dl380_gen11 import ARCHIVE

SYSTEM = "/redfish/v1/Systems/1"
THERMAL = "/redfish/v1/Chassis/1/Thermal"
MEDIA = "/redfish/v1/Managers/1/VirtualMedia/2"
IMAGE = "http://192.0.2.10/probe.iso"


@pytest.fixture
def control(monkeypatch, tmp_path):
    snapshot = redfish_snapshot.load(ARCHIVE)
    class RF:
        def __init__(self):
            self.data = copy.deepcopy(snapshot["resources"])
            self.writes = []
        def set_deadline(self, deadline):
            pass
        def close(self):
            pass
        def get(self, path):
            return copy.deepcopy(self.data.get(path, {}).get("body"))
        def patch(self, path, body, use_etag=True):
            assert use_etag is False
            self.writes.append(("PATCH", path, body))
            self.data[path]["body"]["Oem"]["Hpe"].update(body["Oem"]["Hpe"])
            return 200, {}
        def post(self, path, body):
            self.writes.append(("POST", path, body))
            media = self.data[MEDIA]["body"]
            inserted = path.endswith("InsertMedia")
            media.update(Inserted=inserted, Image=body.get("Image") if inserted else None)
            return 204, {}
    rf = RF()
    def factory(*args, **kwargs):
        # Each CLI invocation gets a new transport in production. Reset only
        # that invocation's GET wrapper while retaining simulated device state.
        rf.get = RF.get.__get__(rf, RF)
        return rf
    monkeypatch.setattr(runtime, "Redfish", factory)
    monkeypatch.setattr(runtime, "Ipmi", lambda *a, **k: SimpleNamespace(set_deadline=lambda x: None))
    monkeypatch.setattr(runtime.scan, "load", lambda *a, **k: None)
    inv = tmp_path/"inventory.ini"
    config = snapshot["device"]
    inv.write_text("[compute]\nfixture host=192.0.2.1\n[compute:vars]\n" +
                   "\n".join(k+"="+str(v) for k,v in config.items())+"\n")
    def run(command, *args):
        return cli.main([command,"fixture",*args,"-i",str(inv)])
    return rf, run


def test_media_mount_eject_and_occupied_protection(control):
    rf, run = control
    assert run("nodevm","mount",IMAGE)==0
    assert rf.writes[-1]==("POST",MEDIA+"/Actions/VirtualMedia.InsertMedia",
                           {"Image":IMAGE,"Inserted":True,"WriteProtected":True})
    assert run("nodevm","mount",IMAGE)==0 and len(rf.writes)==1
    assert run("nodevm","mount","http://192.0.2.10/other.iso")==1
    assert run("nodevm","eject","http://192.0.2.10/other.iso")==1
    assert len(rf.writes)==1
    assert run("nodevm","eject",IMAGE)==0
    assert rf.data[MEDIA]["body"]["Inserted"] is False


@pytest.mark.parametrize("command,args", [("nodevm",["mount",IMAGE])])
def test_wrong_live_model_never_writes(control,command,args):
    rf,run=control
    rf.data[SYSTEM]["body"]["Model"]="Other server"
    assert run(command,*args)==1
    assert not rf.writes


def test_media_rejects_unverified_action_target(control):
    rf,run=control
    rf.data[MEDIA]["body"]["Actions"]["#VirtualMedia.InsertMedia"]["target"]="/wrong"
    assert run("nodevm","mount",IMAGE)==1
    assert not rf.writes

@pytest.mark.parametrize("code,body,success", [
    (204,None,True),(200,{},True),
    (200,{"error":{"@Message.ExtendedInfo":[{"MessageId":"Base.1.0.Success"}]}},True),
    (200,{"error":{"@Message.ExtendedInfo":[{"MessageId":"iLO.2.37.ResetInProgress"}]}},False),
    (200,{"error":{"@Message.ExtendedInfo":[]}},False),
    (400,{},False),(412,{},False),
    (200,{"error":{"@Message.ExtendedInfo":[{"MessageId":"Base.1.0.Success"},{"MessageId":"Base.1.0.GeneralError"}]}},False),
])
def test_hpe_write_response_classification(code,body,success):
    from nodetools_runtime.oem.generic.hpe_controls import require_write
    from nodetools_runtime.errors import TransportError
    if success:
        require_write((code,body))
    else:
        with pytest.raises(TransportError):
            require_write((code,body))


@pytest.mark.parametrize("protocol", ["http","https"])
def test_actual_hardware_media_write_sequences(protocol,control):
    import json
    from pathlib import Path
    rf,run=control
    evidence=json.loads((Path(__file__).parent/"fixtures/hpe_dl380_media_writes.json").read_text())
    row=evidence["protocols"][protocol]
    for ident in ("1","2"):
        rf.data[MEDIA.rsplit("/",1)[0]+"/"+ident]["body"]=copy.deepcopy(row["baseline"][ident])
    calls=[]
    def post(path,body):
        expected=row["writes"][len(calls)]
        assert (path,body)==(expected["path"],expected["request"])
        calls.append((path,body))
        state="mounted" if len(calls)==1 else "final"
        rf.data[MEDIA]["body"]=copy.deepcopy(row[state]["2"])
        return expected["status"],copy.deepcopy(expected["body"])
    rf.post=post
    assert run("nodevm","mount",row["url"])==0
    assert run("nodevm","status")==0
    assert run("nodevm","eject",row["url"])==0
    assert run("nodevm","status")==0
    assert len(calls)==2
    assert row["power_and_boot_preserved"] is True
    assert any(r["method"]=="GET" and r["bytes"]>0 for r in row["image_requests"])


@pytest.mark.parametrize("value", ["00:00:00:00:00:00","ff:ff:ff:ff:ff:ff","01:00:5e:00:00:01","bad"])
def test_invalid_physical_mac_is_rejected(value,control):
    rf,run=control
    rf.data[SYSTEM+"/EthernetInterfaces/9"]["body"]["MACAddress"]=value
    assert run("nodemacs")==1


def test_published_media_write_evidence_matches_manifest():
    import hashlib,json
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    manifest=json.loads((root/"docs/redfish-archives/generic/gen11/manifests/hpe/compute/proliant-dl380-gen11.json").read_text())
    entries=manifest["write_validation"]
    assert {r["protocol"] for r in entries}=={"http","https"}
    for record in entries:
        path=root/record["fixture"]
        assert hashlib.sha256(path.read_bytes()).hexdigest()==record["fixture_sha256"]
        fixture=json.loads(path.read_text())
        assert (fixture["model"],fixture["bmc_firmware"])==(manifest["model"],record["bmc_version"])
        assert record["protocol"] in fixture["protocols"]


@pytest.mark.parametrize("action",["max","auto"])
def test_fan_control_stays_disabled_until_independent_acceptance(action,control):
    rf,run=control
    assert run("nodefan",action)==1
    assert not rf.writes
