from inventory_fixtures import DEFAULTS
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodetools_runtime import cli
from nodetools_runtime.audit import redfish_snapshot
from nodetools_runtime.core import runtime
from test_hpe_dl380_gen11 import ARCHIVE

SYSTEM = "/redfish/v1/Systems/1"
THERMAL = "/redfish/v1/Chassis/1/Thermal"
NETWORK = "/redfish/v1/Managers/1/NetworkProtocol"
MEDIA = "/redfish/v1/Managers/1/VirtualMedia/2"
IMAGE = "http://192.0.2.10/probe.iso"


@pytest.fixture
def control(monkeypatch, tmp_path):
    snapshot = redfish_snapshot.load(ARCHIVE)
    class RF:
        def __init__(self):
            self.data = copy.deepcopy(snapshot["resources"])
            self.data.update(json.loads((Path(__file__).parent/"fixtures/hpe_dl380_thermal_control.json").read_text()))
            self.data[NETWORK] = {"status": 200, "body": {"@odata.id": NETWORK, "VirtualMedia": {"ProtocolEnabled": True, "Port": 17988}, "Oem": {"Hpe": {"ConfigurationSettings": "Current"}}}}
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
            if path == NETWORK:
                self.data[path]["body"]["VirtualMedia"].update(body["VirtualMedia"])
                return 200, {}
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
    monkeypatch.setattr(runtime.scan, "_read", lambda *a, **k: None)
    inv = tmp_path/"inventory.ini"
    config = snapshot["device"]
    inv.write_text(DEFAULTS + "[compute]\nfixture host=192.0.2.1\n[compute:vars]\n" +
                   "\n".join(k+"="+str(v) for k,v in config.items() if k not in ("generation", "system_model", "model"))+"\n")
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
    from nodetools_runtime.oem.vendors.hpe.generic.controls import require_write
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


@pytest.mark.parametrize("value", ["00:00:00:00:00:00","ff:ff:ff:ff:ff:ff","01:00:5e:00:00:01","bad",None,"02:45:d0:93:d5:38"])
def test_reported_mac_is_preserved(value,control,capsys):
    rf,run=control
    rf.data[SYSTEM+"/EthernetInterfaces/9"]["body"]["MACAddress"]=value
    assert run("nodemacs")==0
    rows = capsys.readouterr().out.splitlines()
    assert len(rows) == 6 and any(row.endswith("9," + (value or "NA")) for row in rows)


def test_published_media_write_evidence_matches_manifest():
    import hashlib,json
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    manifest=json.loads((root/"docs/hardware/hpe/generic/proliant-dl380-gen11/redfish-archives/manifests/compute/proliant-dl380-gen11.json").read_text())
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
    import nodetools_runtime.oem.vendors.hpe.generic.controls as hpe_controls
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
    import nodetools_runtime.oem.vendors.hpe.generic.controls as hpe_controls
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
    import nodetools_runtime.oem.vendors.hpe.generic.controls as hpe_controls
    rf,run=control
    root=Path(__file__).resolve().parents[1]
    manifest=json.loads((root/"docs/hardware/hpe/generic/proliant-dl380-gen11/redfish-archives/manifests/compute/proliant-dl380-gen11.json").read_text())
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


@pytest.mark.parametrize("action", ["mount", "insert"])
def test_media_enables_service_before_insert_and_is_idempotent(control, action):
    rf, run = control
    rf.data[NETWORK]["body"]["VirtualMedia"]["ProtocolEnabled"] = False
    assert run("nodevm", action, IMAGE) == 0
    assert [item[:2] for item in rf.writes] == [
        ("PATCH", NETWORK), ("POST", MEDIA + "/Actions/VirtualMedia.InsertMedia")]
    assert rf.writes[0][2] == {"VirtualMedia": {"ProtocolEnabled": True}}
    assert rf.data[NETWORK]["body"]["VirtualMedia"]["Port"] == 17988
    assert run("nodevm", action, IMAGE) == 0
    assert len(rf.writes) == 2


@pytest.mark.parametrize("value", [None, "true", 1, {}, []])
def test_media_unknown_service_state_never_writes(control, value):
    rf, run = control
    rf.data[NETWORK]["body"]["VirtualMedia"]["ProtocolEnabled"] = value
    assert run("nodevm", "mount", IMAGE) == 1
    assert not rf.writes


@pytest.mark.parametrize("failure", ["rejected", "unchanged", "pending"])
def test_media_enable_failure_never_inserts(control, failure):
    rf, run = control
    rf.data[NETWORK]["body"]["VirtualMedia"]["ProtocolEnabled"] = False
    def patch(path, body):
        rf.writes.append(("PATCH", path, body))
        if failure == "rejected":
            return 403, {}
        if failure == "pending":
            return 200, {"error": {"@Message.ExtendedInfo": [{"MessageId": "iLO.2.37.ResetInProgress"}]}}
        return 200, {}
    rf.patch = patch
    assert run("nodevm", "mount", IMAGE) == 1
    assert len(rf.writes) == 1


def test_media_status_and_eject_do_not_enable_service(control):
    rf, run = control
    rf.data[NETWORK]["body"]["VirtualMedia"]["ProtocolEnabled"] = False
    assert run("nodevm", "status") == 0
    assert run("nodevm", "eject", IMAGE) == 0
    assert not rf.writes


def test_media_occupied_slot_never_enables_service(control):
    rf, run = control
    rf.data[NETWORK]["body"]["VirtualMedia"]["ProtocolEnabled"] = False
    rf.data[MEDIA]["body"].update(Inserted=True, Image="https://192.0.2.20/other.iso")
    assert run("nodevm", "mount", IMAGE) == 1
    assert not rf.writes


def test_hpe_models_have_independent_layouts():
    from nodetools_runtime.oem.vendors.hpe.generic.models import HpeIlo
    from nodetools_runtime.oem.vendors.hpe.generic.dl325_gen10_plus import HpeDl325
    from nodetools_runtime.oem.vendors.hpe.generic.dl380_gen11 import HpeDl380Gen11
    assert HpeDl325.__bases__ == (HpeIlo,)
    assert HpeDl380Gen11.__bases__ == (HpeIlo,)
    assert not issubclass(HpeDl380Gen11, HpeDl325)
    assert HpeDl325.fan_actions == ()
    assert HpeDl380Gen11.fan_actions == ("auto", "max")
    assert len(HpeDl325.direct_read_sets["fan"][0]["readings"]) == 8
    assert len(HpeDl380Gen11.direct_read_sets["fan"][0]["readings"]) == 6


@pytest.mark.parametrize("confirmed", [True, False])
def test_media_lost_enable_response_reads_back_without_repeating_patch(control, confirmed):
    from requests.exceptions import ConnectionError
    from nodetools_runtime.errors import TransportError
    rf, run = control
    rf.data[NETWORK]["body"]["VirtualMedia"]["ProtocolEnabled"] = False
    def patch(path, body):
        rf.writes.append(("PATCH",path,body))
        rf.data[NETWORK]["body"]["VirtualMedia"]["ProtocolEnabled"] = confirmed
        raise TransportError("lost response") from ConnectionError("closed")
    rf.patch = patch
    assert run("nodevm", "mount", IMAGE) == (0 if confirmed else 1)
    assert sum(row[0]=="PATCH" for row in rf.writes)==1
    assert any(row[0]=="POST" for row in rf.writes) is confirmed


def test_media_staged_enable_requires_separate_reset(control, capsys):
    rf,run=control
    rf.data[NETWORK]["body"]["VirtualMedia"]["ProtocolEnabled"]=False
    def patch(path,body):
        rf.writes.append(("PATCH",path,body))
        rf.data[NETWORK]["body"]["VirtualMedia"]["ProtocolEnabled"]=True
        return 200,{"error":{"@Message.ExtendedInfo":[{"MessageId":"iLO.2.37.ResetRequired"}]}}
    rf.patch=patch
    assert run("nodevm","mount",IMAGE)==1
    assert len(rf.writes)==1
    assert "requires an iLO reset" in capsys.readouterr().out


def test_media_pending_settings_never_bypasses_reset_requirement(control):
    rf,run=control
    rf.data[NETWORK]["body"]["Oem"]["Hpe"]["ConfigurationSettings"]="SomePendingReset"
    assert run("nodevm","mount",IMAGE)==1
    assert not rf.writes


def test_media_unknown_active_settings_never_writes(control):
    rf,run=control
    rf.data[NETWORK]["body"].pop("Oem")
    assert run("nodevm","mount",IMAGE)==1
    assert not rf.writes


def test_media_cli_partial_failure_does_not_suppress_ready_node(control, monkeypatch, tmp_path, capsys):
    rf,_=control
    good=rf
    bad=type(rf)()
    bad.data[NETWORK]["body"]["Oem"]["Hpe"]["ConfigurationSettings"]="SomePendingReset"
    monkeypatch.setattr(runtime,"Redfish",lambda address,*a,**k: good if address=="192.0.2.1" else bad)
    snapshot=redfish_snapshot.load(ARCHIVE)
    inv=tmp_path/"bulk.ini"
    inv.write_text(DEFAULTS + "[compute]\nfixture1 host=192.0.2.1\nfixture2 host=192.0.2.2\n[compute:vars]\n"+
                   "\n".join(k+"="+str(v) for k,v in snapshot["device"].items() if k not in ("generation", "system_model", "model"))+"\n")
    assert cli.main(["nodevm","fixture[1-2]","mount",IMAGE,"-i",str(inv),"--jobs","2"])==1
    text=capsys.readouterr().out
    assert "fixture1:" in text and "fixture2: ERROR" in text
    assert good.writes[-1][0]=="POST"
    assert not bad.writes


def test_media_prepare_honors_selected_resource_ids(control):
    from nodetools_runtime.oem.vendors.hpe.generic.controls import prepare_media
    rf,_=control
    data=json.loads(json.dumps(rf.data).replace("/Managers/1","/Managers/selected")
                    .replace("/Systems/1","/Systems/selected"))
    calls=[]
    class Selected:
        def get(self,path):
            calls.append(path)
            return copy.deepcopy(data.get(path,{}).get("body"))
    prepare_media(SimpleNamespace(vars={"manager_id":"selected","system_id":"selected"},
                                  redfish=Selected()),SimpleNamespace(image=IMAGE))
    assert calls==["/redfish/v1/Systems/selected",
                   "/redfish/v1/Managers/selected/VirtualMedia/1",
                   "/redfish/v1/Managers/selected/VirtualMedia/2",
                   "/redfish/v1/Managers/selected/NetworkProtocol"]


def test_media_wrong_service_identity_never_writes(control):
    rf,run=control
    rf.data[NETWORK]["body"]["@odata.id"]="/redfish/v1/Managers/other/NetworkProtocol"
    assert run("nodevm","mount",IMAGE)==1
    assert not rf.writes


def readiness_fixture():
    return json.loads((Path(__file__).parent/"fixtures/hpe_dl380_vm_readiness.json").read_text())


def test_actual_pending_enable_is_blocked_before_insert(control):
    rf,run=control
    row=readiness_fixture()["pending_enable"]
    rf.data[NETWORK]["body"]=copy.deepcopy(row["network_disabled"])
    def patch(path,body):
        expected=row["enable_write"]
        assert (path,body)==(expected["path"],expected["request"])
        rf.writes.append(("PATCH",path,body))
        rf.data[NETWORK]["body"]=copy.deepcopy(row["network_staged"])
        return expected["status"],copy.deepcopy(expected["body"])
    rf.patch=patch
    assert run("nodevm","mount",IMAGE)==row["mount_exit"]==1
    assert len(rf.writes)==1
    assert row["reset_required_blocked_insert"] and row["insert_requests"]==0
    assert run("nodevm","mount",IMAGE)==1 and len(rf.writes)==1


@pytest.mark.parametrize("protocol",["http","https"])
def test_actual_active_service_mount_request_contract(protocol,control,monkeypatch):
    rf,run=control
    row=readiness_fixture()["enabled_protocols"][protocol]
    rf.data[NETWORK]["body"]=copy.deepcopy(row["network"])
    for ident in ("1","2"):
        rf.data[MEDIA.rsplit("/",1)[0]+"/"+ident]["body"]=copy.deepcopy(row["baseline"][ident])
    calls=[]
    original=type(rf).get
    def get(self,path):
        calls.append(path)
        return original(self,path)
    monkeypatch.setattr(type(rf),"get",get)
    writes=[]
    def post(path,body):
        expected=row["writes"][len(writes)]
        assert (path,body)==(expected["path"],expected["request"])
        writes.append((path,body))
        rf.data[MEDIA]["body"]=copy.deepcopy(row["mounted" if len(writes)==1 else "final"]["2"])
        return expected["status"],copy.deepcopy(expected["body"])
    rf.post=post
    assert run("nodevm","mount",row["url"])==0
    identity = ["/redfish/v1", "/redfish/v1/Managers/1", SYSTEM]
    assert calls == identity + [r["path"] for r in row["mount_requests"] if r["method"]=="GET"]
    assert not rf.writes
    assert run("nodevm","eject",row["url"])==0
    assert len(writes)==2 and row["host_boot_power_preserved"]
    assert any(r["method"]=="GET" and r["bytes"]>0 for r in row["image_requests"])


def test_published_readiness_evidence_checksum():
    import hashlib
    root=Path(__file__).resolve().parents[1]
    manifest=json.loads((root/"docs/hardware/hpe/generic/proliant-dl380-gen11/redfish-archives/manifests/compute/proliant-dl380-gen11.json").read_text())
    record=manifest["virtual_media_readiness_validation"]
    assert hashlib.sha256((root/record["fixture"]).read_bytes()).hexdigest()==record["fixture_sha256"]
    evidence=readiness_fixture()
    assert evidence["model"]==manifest["model"]
    assert evidence["cleanup"]["ready"] and evidence["cleanup"]["media_empty"]
    assert evidence["cleanup"]["network"]["Oem"]["Hpe"]["ConfigurationSettings"]=="Current"


def test_optical_eject_without_url(control):
    rf, run = control
    assert run("nodevm", "mount", IMAGE) == 0
    assert run("nodevm", "eject") == 0
    assert rf.writes[-1] == ("POST", MEDIA + "/Actions/VirtualMedia.EjectMedia", {})
    count = len(rf.writes)
    assert run("nodevm", "eject") == 0
    assert run("nodevm", "stop") == 1
    assert len(rf.writes) == count
