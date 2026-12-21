from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime import oem
from nodetools_runtime.errors import NodetoolsError, TransportError
from nodetools_runtime.oem.vendors.smc.hgx import accounts as smc
from nodetools_runtime.oem.vendors.lenovo.hgx import accounts as lenovo


def node(vendor, redfish=None, ipmi=None):
    credentials={"bmc_username":"existing_admin","bmc_password":"old-secret",
                 "ipmi_bmc_username":"existing_admin","ipmi_bmc_password":"old-secret"}
    return SimpleNamespace(name="offline",address="192.0.2.1",role="compute",
                           vars={"platform":"hgx","oem":vendor},cred=credentials.get,
                           options=SimpleNamespace(timeout=10,node_timeout=30,node_timeout_default=False),
                           odm=type(oem.get(vendor))(),redfish=redfish,ipmi=ipmi)


class Accounts:
    def __init__(self):
        self.rows={"1":{"Id":"1","UserName":"root","Enabled":True,"RoleId":"Administrator"}}
        self.writes=[]
    def get(self,path):
        if path==smc.BASE:
            return {"Members":[{"@odata.id":smc.BASE+"/"+ident} for ident in self.rows]}
        return deepcopy(self.rows.get(path.rsplit("/",1)[-1]))
    def post(self,path,body):
        assert path==smc.BASE
        self.writes.append(("POST",path,deepcopy(body)))
        self.rows["8"]=dict(body,Id="8")
        return 201,{"Id":"8"}
    def delete(self,path):
        self.writes.append(("DELETE",path))
        self.rows.pop(path.rsplit("/",1)[-1])
        return 204,None


def test_smc_create_readback_delete_and_preserve_root():
    rf=Accounts()
    device=node("smc",rf)
    before=deepcopy(rf.rows["1"])
    assert "created and verified" in device.odm.bmc_account(device,"add","operator","new-secret")[0]
    assert rf.writes==[("POST",smc.BASE,{"UserName":"operator","Password":"new-secret",
                       "RoleId":"Administrator","Enabled":True,"AccountTypes":["Redfish","IPMI"]})]
    listed=device.odm.bmc_account(device,"list")
    assert "new-secret" not in str(listed)
    assert any("operator" in line for line in listed)
    device.odm.bmc_account(device,"delete","operator")
    assert rf.writes[-1]==("DELETE",smc.BASE+"/8")
    assert rf.rows=={"1":before}


@pytest.mark.parametrize("name",("root","ADMIN","existing_admin"))
def test_smc_protects_administrator(name):
    rf=Accounts();device=node("smc",rf)
    with pytest.raises(NodetoolsError,match="protected"):
        device.odm.bmc_account(device,"delete",name)
    assert not rf.writes


def test_smc_rejected_create_is_not_retried():
    rf=Accounts();rf.post=Mock(return_value=(500,{"error":{}}))
    device=node("smc",rf)
    with pytest.raises(NodetoolsError):
        device.odm.bmc_account(device,"add","operator","new-secret")
    assert rf.post.call_count==1


class IpmiUsers:
    def __init__(self,fail=False):
        self.calls=[];self.name="";self.enabled=False;self.fail=fail
    def run(self,*args):
        self.calls.append(args)
        if args[:2]==("user","list"):
            flags="true true true ADMINISTRATOR" if self.enabled else "false false false NO ACCESS"
            return "1 root false true true ADMINISTRATOR\n"+f"8 {self.name:16} {flags}\n"
        if args[:3]==("user","set","name"):self.name=args[4]
        if args[:3]==("user","set","password") and self.fail:
            raise TransportError("controller rejected password")
        if args[:2]==("channel","setaccess"):self.enabled="ipmi=on" in args
        return ""


def test_aivres_legacy_create_and_sol_sequence():
    client=IpmiUsers();device=node("aivres",ipmi=client)
    result=device.odm.bmc_account(device,"add","operator","new-secret")
    assert "configured" in result[0]
    assert client.calls==[
        ("user","list","1"),
        ("user","set","name","8","operator"),
        ("user","set","password","8","new-secret"),
        ("user","enable","8"),
        ("channel","setaccess","1","8","callin=on","ipmi=on","link=on","privilege=4"),
        ("sol","payload","enable","1","8"),
        ("sol","set","enabled","true","1"),
        ("user","list","1"),
    ]
    device.odm.bmc_account(device,"delete","operator")
    assert not client.name and not client.enabled
    assert "new-secret" not in str(result)


def test_aivres_stops_on_password_failure():
    client=IpmiUsers(fail=True);device=node("aivres",ipmi=client)
    with pytest.raises(TransportError,match="1 steps completed"):
        device.odm.bmc_account(device,"add","operator","new-secret")
    assert len(client.calls)==3


@pytest.mark.parametrize("selector", ["9", "operator"])
def test_dell_admin_readback(selector):
    from nodetools_runtime.oem.vendors.dell.hgx.accounts import URI
    rf = Mock()
    rf.url.side_effect = str
    rf._etags = {URI: "etag"}
    attrs = {"Users.9.UserName": "operator", "Users.9.Enable": "Enabled",
             "Users.9.Role": "Operator", "Users.9.IpmiLanPrivilege": "User", "Users.9.SolEnable": "Enabled"}
    rf.get.return_value = {"Attributes": attrs}
    def update(path, body):
        assert path == URI
        assert body == {"Attributes": {"Users.9.Role": "Administrator", "Users.9.IpmiLanPrivilege": "Administrator"}}
        attrs.update(body["Attributes"])
        return 204, {}
    rf.patch.side_effect = update
    d = node("dell", redfish=rf)
    for expected in ("verified", "unchanged"):
        assert expected in d.odm.bmc_account(d, "role", selector, "Administrator")[0]
    assert rf.patch.call_count == 1
    assert [c.args for c in rf.get.call_args_list] == [(URI,)] * 3


@pytest.mark.parametrize("failure", ["none", "patch", "login", "ipmi", "disabled", "missing", "duplicate"])
def test_dell_password(monkeypatch, failure):
    from nodetools_runtime.oem.vendors.dell.hgx import accounts as a
    rf = Mock(debug_label="debug")
    d = node("dell", redfish=rf)
    path = a.BASE+"/2"
    rf.url.side_effect = str
    rf._etags = {path: "etag"}
    attrs = {"Users.2.UserName": "root", "Users.2.Enable": "Disabled" if failure == "disabled" else "Enabled"}
    if failure == "duplicate":
        attrs["Users.3.UserName"] = "root"
    row = {"Id": "2", "@odata.id": path, "UserName": "root", "Enabled": True}
    rf.get.side_effect = {a.URI: {"Attributes": attrs}, path: row}.get
    fresh, ipmi = Mock(), Mock()
    monkeypatch.setattr(a, "Redfish", fresh)
    monkeypatch.setattr(a, "Ipmi", ipmi)
    fresh.return_value.get.return_value = None if failure == "login" else row
    secret = d.cred("bmc_password")
    def write(uri, body, etag_source):
        assert rf.debug_label is None
        if failure == "patch":
            raise TransportError(secret)
        return 204, {}
    rf.patch.side_effect = write
    if failure == "ipmi":
        ipmi.return_value.run.side_effect = TransportError(secret)
    def run():
        return d.odm.bmc_account(d, "password", "absent" if failure == "missing" else "root", secret)
    if failure == "none":
        assert "IPMI status verified" in run()[0]
    else:
        with pytest.raises(NodetoolsError) as error:
            run()
        assert secret not in str(error.value)
    assert rf.debug_label == "debug"
    if failure in ("disabled", "missing", "duplicate"):
        rf.patch.assert_not_called()
        return
    rf.patch.assert_called_once_with(path, {"Password": secret}, etag_source=path)
    if failure in ("login", "patch"):
        ipmi.assert_not_called()
    else:
        ipmi.assert_called_once_with(d.address, "root", secret, use_env=True)
        ipmi.return_value.run.assert_called_once_with("power", "status")


def test_lenovo_onecli_protocols_and_ipmi_check(monkeypatch):
    device=node("lenovo")
    monkeypatch.setattr(lenovo.shutil,"which",lambda name:"/vendor/onecli")
    state={"created":False};calls=[]
    def run(argv,**kwargs):
        calls.append(argv)
        action=argv[3]
        if action=="create":state["created"]=True
        stdout="operator 8 admin" if state["created"] else "root 1 admin"
        return SimpleNamespace(returncode=0,stdout=stdout,stderr="")
    monkeypatch.setattr(lenovo.subprocess,"run",run)
    verifier=Mock()
    monkeypatch.setattr(lenovo,"Ipmi",lambda *args, **kwargs:verifier)
    assert "verified" in device.odm.bmc_account(device,"add","operator","new-secret")[0]
    assert [row[3] for row in calls]==["list","create","list","set","list"]
    assert calls[-2][-2:]==["--accounttypes","IPMI,Redfish,WebUI,ManagerConsole"]
    verifier.run.assert_called_once_with("user","list","1")


def test_out_of_band_ipmi_password_command_debug_is_redacted(monkeypatch, capsys):
    from nodetools_runtime.transport.ipmi import Ipmi
    sent=[]
    def run(argv, **kwargs):
        sent.append(argv)
        return SimpleNamespace(returncode=0,stdout="",stderr="")
    monkeypatch.setattr("nodetools_runtime.transport.ipmi.subprocess.run", run)
    client=Ipmi("192.0.2.1","admin","old-secret",tool="ipmitool")
    client.debug_label="offline"
    client.run("user","set","password","8","new-secret")
    assert "new-secret" not in capsys.readouterr().err
    assert sent[0][-1]=="new-secret"


@pytest.mark.parametrize("table", ("operator 8 admin", "| 8 | operator | Administrator | Enabled |"))
def test_lenovo_accepts_both_documented_onecli_tables(monkeypatch, table):
    device = node("lenovo")
    monkeypatch.setattr(lenovo.shutil, "which", lambda name: "/vendor/onecli")
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=0, stdout=table, stderr="")
    monkeypatch.setattr(lenovo.subprocess, "run", run)
    verifier = Mock()
    monkeypatch.setattr(lenovo, "Ipmi", lambda *args, **kwargs: verifier)
    device.odm.bmc_account(device, "add", "operator", "new-secret")
    assert [row[3] for row in calls] == ["list", "set", "list"]
    assert calls[1][calls[1].index("--id") + 1] == "8"
    verifier.set_deadline.assert_called_once()


def test_password_failure_exception_redacts_both_credentials(monkeypatch):
    from nodetools_runtime.transport.ipmi import Ipmi
    monkeypatch.setattr("nodetools_runtime.transport.ipmi.subprocess.run",
                        lambda *args, **kwargs: SimpleNamespace(
                            returncode=1, stdout="", stderr="old-secret new-secret rejected"))
    client = Ipmi("192.0.2.1", "admin", "old-secret", tool="ipmitool")
    with pytest.raises(TransportError) as error:
        client.run("user", "set", "password", "8", "new-secret")
    assert "old-secret" not in str(error.value)
    assert "new-secret" not in str(error.value)


def test_dgx_operator_create_password_and_verification(monkeypatch):
    from nodetools_runtime.oem.vendors.nvidia.hgx import accounts as dgx
    rf = Accounts()
    rf.patch = Mock(return_value=(204, None))
    device = node("dgx", rf)
    verify = Mock()
    monkeypatch.setattr(dgx, "verify", verify)
    device.odm.bmc_account(device, "add", "operator", "new-secret")
    assert rf.writes == [("POST", smc.BASE, {"UserName": "operator",
                                        "Password": "new-secret", "RoleId": "Operator"})]
    device.odm.bmc_account(device, "password", "operator", "changed-secret")
    rf.patch.assert_called_once_with(smc.BASE + "/8", {"Password": "changed-secret"})
    assert verify.call_count == 2


@pytest.mark.parametrize("kind, expected", [
    ("401", "HTTP 401"), ("403", "HTTP 403"), ("redirect", "redirect refused"),
    ("timeout", "timeout"), ("connection", "ConnectionError"), ("deadline", "no write sent")])
def test_dell_password_diagnostics(kind, expected):
    from nodetools_runtime.oem.vendors.dell.hgx import accounts as a
    path = a.BASE + "/2"
    rf = Mock(debug_label="debug")
    rf.url.side_effect = str
    rf._etags = {path: "etag"}
    rf.get.return_value = {"Id": "2", "UserName": "root", "Enabled": True, "@odata.id": path}
    secret = "test-only-secret"
    exc = {"redirect": a.WriteRedirect(secret), "timeout": a.TransportTimeout(secret),
           "connection": TransportError(secret),
           "deadline": TransportError("deadline exceeded before PATCH " + path)}.get(
               kind, a.AuthError(secret + " returned " + kind))
    if kind == "connection":
        exc.__cause__ = ConnectionError(secret)
    rf.patch.side_effect = exc
    with pytest.raises(TransportError) as error:
        a.password(node("dell", redfish=rf), "2", "root", secret)
    assert expected in str(error.value) and secret not in str(error.value)
    assert rf.debug_label == "debug" and rf.patch.call_count == 1


@pytest.mark.parametrize("explicit,configured,expected", [
    (False, None, {"timeout": 20}), (True, None, {}), (False, "8", {})])
def test_dell_password_timeout(explicit, configured, expected):
    from nodetools_runtime.oem.vendors.dell.hgx import accounts as a
    path = a.BASE + "/2"
    rf = Mock(timeout=8)
    rf.url.side_effect = str
    rf._etags = {path: "etag"}
    rf.get.return_value = {"Id": "2", "UserName": "root", "Enabled": True, "@odata.id": path}
    rf.patch.return_value = (403, {})
    d = node("dell", redfish=rf)
    d.options.timeout_explicit = explicit
    d.vars["redfish_timeout"] = configured
    with pytest.raises(TransportError):
        a.password(d, "2", "root", "placeholder")
    rf.patch.assert_called_once_with(path, {"Password": "placeholder"}, etag_source=path, **expected)
