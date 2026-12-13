import copy
import json
from pathlib import Path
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
            self.data.update(json.loads((Path(__file__).parent/"fixtures/hpe_dl380_thermal_control.json").read_text()))
            self.writes = []
        def set_deadline(self, deadline):
            self._deadline = deadline
        def close(self):
            pass
        def get(self, path):
            return copy.deepcopy(self.data.get(path, {}).get("body"))
        def fork(self):
            return self
        def get_raw(self, path):
            return 200, self.get(path)
        def patch(self, path, body, use_etag=True):
            self.writes.append(("PATCH", path, body))
            self.data[path]["body"]["Oem"]["Hpe"].update(body["Oem"]["Hpe"])
            self.data[THERMAL]["body"]["Oem"]["Hpe"].update(body["Oem"]["Hpe"])
            maximum = body["Oem"]["Hpe"]["ThermalConfiguration"] == "MaximumCooling"
            for fan in self.data[THERMAL]["body"]["Fans"]:
                fan["Reading"] = 100 if maximum else 13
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
        budget = ["--node-timeout","210"] if command=="nodefan" and "--node-timeout" not in args else []
        return cli.main([command,"fixture",*args,"-i",str(inv),*budget])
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
    entries=[r for r in manifest["write_validation"] if r["capability"]=="vm"]
    assert {r["protocol"] for r in entries}=={"http","https"}
    for record in entries:
        path=root/record["fixture"]
        assert hashlib.sha256(path.read_bytes()).hexdigest()==record["fixture_sha256"]
        fixture=json.loads(path.read_text())
        assert (fixture["model"],fixture["bmc_firmware"])==(manifest["model"],record["bmc_version"])
        assert record["protocol"] in fixture["protocols"]


def test_fan_max_auto_and_idempotence(control):
    rf,run=control
    assert run("nodefan","max")==0
    assert rf.writes[-1]==("PATCH","/redfish/v1/Chassis/1/ThermalSubsystem",
                           {"Oem":{"Hpe":{"ThermalConfiguration":"MaximumCooling"}}})
    assert run("nodefan","max")==0 and len(rf.writes)==1
    assert run("nodefan","auto")==0
    assert all(f["Reading"]==13 for f in rf.data[THERMAL]["body"]["Fans"])


def test_fan_small_budget_rejected_before_write(control):
    rf,run=control
    assert run("nodefan","max","--node-timeout","30")==1
    assert not rf.writes


@pytest.mark.parametrize("outcome",["reset","lost-response"])
def test_fan_pending_or_lost_response_requires_readback_without_rewrite(outcome,control,monkeypatch):
    from requests.exceptions import ReadTimeout
    from nodetools_runtime.errors import TransportError
    from nodetools_runtime.oem.generic import hpe_controls
    rf,run=control
    original=rf.patch
    def patch(path,body):
        result=original(path,body)
        if outcome=="reset":
            return 200,{"error":{"@Message.ExtendedInfo":[{"MessageId":"iLO.2.37.ResetInProgress"}]}}
        try:
            raise ReadTimeout("simulated response loss")
        except ReadTimeout as exc:
            raise TransportError("ambiguous write") from exc
    rf.patch=patch
    pauses=[]
    monkeypatch.setattr(hpe_controls.time,"sleep",lambda seconds:pauses.append(seconds))
    assert run("nodefan","max")==0
    assert len(rf.writes)==1
    assert pauses==[30]


def test_fan_invalid_readback_never_reports_success(control,monkeypatch):
    from nodetools_runtime.oem.generic import hpe_controls
    rf,run=control
    original=rf.patch
    def patch(path,body):
        result=original(path,body)
        rf.data[THERMAL]["body"]["Fans"][0]["Reading"]=99
        return result
    rf.patch=patch
    monkeypatch.setattr(hpe_controls.time,"sleep",lambda seconds:None)
    assert run("nodefan","max")==1
    assert len(rf.writes)==1


def test_actual_fan_hardware_write_sequence(control,monkeypatch):
    import hashlib
    from nodetools_runtime.oem.generic import hpe_controls
    rf,run=control
    root=Path(__file__).resolve().parents[1]
    manifest=json.loads((root/"docs/redfish-archives/generic/gen11/manifests/hpe/compute/proliant-dl380-gen11.json").read_text())
    record=next(r for r in manifest["write_validation"] if r["capability"]=="fan")
    path=root/record["fixture"]
    assert hashlib.sha256(path.read_bytes()).hexdigest()==record["fixture_sha256"]
    evidence=json.loads(path.read_text())
    assert evidence["model"]==manifest["model"] and evidence["bmc_firmware"]==record["bmc_version"]
    config="/redfish/v1/Chassis/1/ThermalSubsystem"
    for key,uri in (("config",config),("thermal",THERMAL)):
        rf.data[uri]["body"]=copy.deepcopy(evidence["states"]["baseline"][key])
    calls=[]
    def patch(uri,body):
        expected=evidence["steps"][len(calls)]
        assert (uri,body)==(expected["path"],expected["request"])
        assert expected["if_match_used"] is True
        calls.append((uri,body))
        stage=expected["stage"]
        for key,path in (("config",config),("thermal",THERMAL)):
            rf.data[path]["body"]=copy.deepcopy(evidence["states"][stage][key])
        return expected["status"],copy.deepcopy(expected["body"])
    rf.patch=patch
    monkeypatch.setattr(hpe_controls.time,"sleep",lambda seconds:None)
    assert run("nodefan","max")==0
    assert run("nodefan","max")==0 and len(calls)==1
    assert run("nodefan","auto")==0
    assert len(calls)==2
    assert evidence["host_rebooted"] is False and evidence["boot_and_power_preserved"] is True


@pytest.mark.parametrize("status",[401,403])
def test_fan_readback_auth_failure_does_not_poll_or_rewrite(status,control):
    rf,run=control
    original=rf.patch
    probes=[]
    def patch(path,body):
        result=original(path,body)
        def rejected(uri):
            probes.append(uri)
            return status,None
        rf.get_raw=rejected
        return result
    rf.patch=patch
    assert run("nodefan","max")==1
    assert len(probes)==1 and len(rf.writes)==1


def test_fan_preview_never_writes(control):
    rf,run=control
    assert run("nodefan","max","--dry-run","--node-timeout","30")==0
    assert not rf.writes
