import io
from pathlib import Path
import json
import shlex
import subprocess
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
import requests

from inventory_fixtures import DEFAULTS
from nodetools_runtime import cli
from nodetools_runtime.commands import completion, vm_diagnostics as diag
from nodetools_runtime.errors import NodetoolsError

URL = "http://192.0.2.10/isos/probe.iso"
CLIENT = "198.51.100.7"
INTERFACES = [
    {"ifname": "mgmt0", "flags": ["UP"], "addr_info": [
        {"family": "inet", "local": "192.0.2.10", "prefixlen": 24}]},
    {"ifname": "data0", "flags": ["UP"], "addr_info": [
        {"family": "inet", "local": "10.0.0.10", "prefixlen": 24}]},
]
ROUTES = [
    {"dst": "default", "gateway": "10.0.0.1", "dev": "data0"},
    {"dst": "198.18.0.0/16", "gateway": "192.0.2.1", "dev": "mgmt0"},
    {"table": "local", "dst": "192.0.2.10", "dev": "mgmt0", "type": "local"},
]
RULES = [{"priority": 0, "table": "local"},
         {"priority": 32766, "table": "main"},
         {"priority": 32767, "table": "default"}]
VM = "/redfish/v1/Managers/1/VirtualMedia"
SAMPLE = b"\x01CD001" + b"x" * 2042


class Raw(io.BytesIO):
    def read(self, amount=-1, decode_content=False):
        return super().read(amount)


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NODETOOLS_INVENTORY", str(tmp_path / "inventory.ini"))
    (tmp_path / "inventory.ini").write_text(
        DEFAULTS + "\n[compute:vars]\noem=smc\ngpu=b200\n"
        "timeout=4\nnode_timeout=40\n[compute]\n"
        "HGX001 host=10.0.0.1\nHGX002 host=10.0.0.2\n")
    from nodetools_runtime.core import scan
    monkeypatch.setattr(scan, "SCAN_CACHE_DIR", str(tmp_path / "cache"))
    state = SimpleNamespace(calls=[], commands=[], media_status=206, media_error=None,
                            reply="data0", bmc_denied=None, remote=False, expected_port=80,
                            routes=json.loads(json.dumps(ROUTES)), rules=list(RULES))
    def send(session, request, **kwargs):
        state.calls.append((request.method, request.url, dict(request.headers), kwargs))
        assert request.method == "GET", "diagnose must never write to BMC or media server"
        p = urlsplit(request.url)
        response = requests.Response()
        response.url = request.url
        response.request = request
        if p.hostname == "192.0.2.10":
            if state.media_error:
                raise state.media_error
            response.status_code = state.media_status
            response.headers["Content-Range"] = "bytes 32768-34815/50000000"
            response.raw = Raw(SAMPLE)
            return response
        assert p.hostname in ("10.0.0.1", "10.0.0.2")
        response.status_code = 401 if p.hostname == state.bmc_denied else 200
        if p.path == VM:
            body = {"Members": [{"@odata.id": VM + "/VirtualMedia" + str(i)} for i in (1,2,3)]}
        else:
            assert p.path in [VM + "/VirtualMedia" + str(i) for i in (1,2,3)]
            body = {"Id": p.path.rsplit("/",1)[-1], "Inserted": False,
                    "Image": None, "ImageName": None}
        response._content = json.dumps(body).encode()
        return response
    def run(args, **kwargs):
        state.commands.append(list(args))
        assert args[0] in ("ip", "ss")
        assert not {"add", "del", "replace", "flush"} & set(args)
        if args[0] == "ss":
            return subprocess.CompletedProcess(args, 0, "LISTEN 0 128 *:80 *:*\n", "")
        if "address" in args:
            body = [] if state.remote else INTERFACES
        elif "rule" in args:
            body = state.rules
        elif "get" in args:
            assert list(args[-4:]) == ["ipproto","tcp","sport",str(state.expected_port)]
            body = [{"dev": state.reply, "gateway": "10.0.0.1"}]
        else:
            assert "route" in args and "show" in args
            body = state.routes
        return subprocess.CompletedProcess(args, 0, json.dumps(body), "")
    monkeypatch.setattr(requests.Session, "send", send)
    monkeypatch.setattr(diag.subprocess, "run", run)
    monkeypatch.setattr(diag.socket, "getaddrinfo",
                        lambda *a, **kw: [(2,1,6,"",("192.0.2.10",80))])
    return state


def invoke(*extra):
    return cli.main(["nodevm", "HGX001", "diagnose", URL, *extra])


def test_cli_diagnose_default_is_read_only_and_does_not_infer_bmc_source(site, capsys):
    assert invoke("-x") == 0
    out, err = capsys.readouterr()
    assert "HTTP Range: PASS" in out
    assert "UNKNOWN; NAT" in out
    assert "NOT VERIFIED" in out and "Temporary route:" not in out
    assert "curl" in err and "HTTP 200" in err
    assert [urlsplit(c[1]).path for c in site.calls if "192.0.2.10" not in c[1]] == [
        VM, VM+"/VirtualMedia1", VM+"/VirtualMedia2", VM+"/VirtualMedia3"]
    media = [c for c in site.calls if "192.0.2.10" in c[1]][0]
    assert "Authorization" not in media[2]
    assert media[2]["Range"] == "bytes=32768-34815"


def test_cli_generates_only_narrow_route_and_matching_rollback(site, capsys):
    assert invoke("--client-ip", CLIENT, "--ingress", "mgmt0") == 1
    out = capsys.readouterr().out
    assert "ingress=mgmt0 reply=data0" in out
    assert "198.51.100.7/32 via 192.0.2.1 dev mgmt0 onlink" in out
    assert "from 192.0.2.10/32 to 198.51.100.7/32 ipproto tcp sport 80" in out
    assert "nothing below was executed" in out
    assert "default route" in out and "BMC" in out
    commands = {}
    for label in ("Temporary route", "Temporary rule", "Rollback rule", "Rollback route"):
        commands[label] = shlex.split(next(line.split(label+": ",1)[1]
                                          for line in out.splitlines() if label+": " in line))
    for kind in ("route","rule"):
        add = commands["Temporary "+kind]
        delete = commands["Rollback "+kind]
        assert add[:3] == delete[:3] and add[4:] == delete[4:]
        assert add[3] == "add" and delete[3] == "del"


def test_symmetric_path_has_no_repair_claim(site, capsys):
    site.reply = "mgmt0"
    assert invoke("--client-ip", CLIENT, "--ingress", "mgmt0") == 0
    out = capsys.readouterr().out
    assert "interfaces match" in out
    assert "does not prove" in out and "Temporary route:" not in out


@pytest.mark.parametrize("status", [200,301,302,307,308,401,403,404,500])
def test_http_failures_are_visible_and_nonzero(site, capsys, status):
    site.media_status = status
    assert invoke() == 1
    assert "HTTP "+str(status) in capsys.readouterr().out
    assert len([c for c in site.calls if "192.0.2.10" in c[1]]) == 1


def test_remote_media_server_does_not_receive_local_route_advice(site, capsys):
    site.remote = True
    assert invoke("--client-ip", CLIENT, "--ingress", "mgmt0") == 1
    out = capsys.readouterr().out
    assert "Server-side routing NOT CHECKED" in out
    assert "Temporary route:" not in out


def test_credentials_query_and_connection_error_are_redacted(site, capsys):
    site.media_error = requests.ConnectionError("secret-token secret-password")
    assert cli.main(["nodevm","HGX001","diagnose",URL+"?token=secret-token",
                     "--vm-user","media","--vm-password","secret-password","-x"]) == 1
    out, err = capsys.readouterr()
    assert "secret-token" not in out+err and "secret-password" not in out+err
    assert "ConnectionError" in out
    media = [c for c in site.calls if "192.0.2.10" in c[1]][0]
    assert media[2]["Authorization"].startswith("Basic ")


def test_mixed_batch_retains_partial_diagnostics(site, capsys):
    site.bmc_denied = "10.0.0.2"
    assert cli.main(["nodevm","HGX[001-002]","diagnose",URL,"--jobs","2"]) == 1
    out = capsys.readouterr().out
    assert "HGX001:" in out and "HGX002:" in out
    assert "BMC media status failed" in out and out.count("HTTP Range: PASS") == 2


@pytest.mark.parametrize("args", [
    ["--capture","0"], ["--capture","nan"], ["--capture","61"],
    ["--client-ip",CLIENT], ["--ingress","mgmt0"],
    ["--client-ip","not-an-ip","--ingress","mgmt0"],
    ["--gateway","192.0.2.1"],
    ["--capture","2","--client-ip",CLIENT,"--ingress","mgmt0"],
])
def test_invalid_options_rejected_before_device_access(site, args):
    assert invoke(*args) == 1
    assert site.calls == [] and site.commands == []


def test_capture_batch_rejected_before_device_access(site):
    assert cli.main(["nodevm","HGX[001-002]","diagnose",URL,"--capture","2"]) == 1
    assert not site.calls


def test_passive_capture_candidate_drives_route_check(site, monkeypatch, capsys):
    monkeypatch.setattr(diag, "capture_connections", lambda *args: [(CLIENT,"mgmt0")])
    assert invoke("--capture","2") == 1
    assert "Temporary rule:" in capsys.readouterr().out


@pytest.mark.parametrize("candidates", [[],[(CLIENT,"mgmt0"),("198.51.100.8","mgmt0")]])
def test_capture_ambiguity_never_produces_route_advice(site, monkeypatch, capsys, candidates):
    def capture(ctx,*args):
        if not candidates:ctx.note("No incoming TCP SYN observed",True)
        return candidates
    monkeypatch.setattr(diag,"capture_connections",capture)
    assert invoke("--capture","2") == 1
    assert "Temporary route:" not in capsys.readouterr().out


def test_missing_capture_permission_is_reported(site, monkeypatch, capsys):
    def denied(*args, **kwargs):raise PermissionError("denied")
    monkeypatch.setattr(diag.subprocess,"Popen",denied)
    assert invoke("--capture","2") == 1
    out=capsys.readouterr().out
    assert "PermissionError" in out and "HTTP Range: PASS" in out


def test_capture_parser_deduplicates_nat_syn_and_ignores_unrelated_packets():
    base="2026-12-18 12:00:00.000001 mgmt0 In IP "
    line=base+CLIENT+".10400 > 192.0.2.10.80: Flags [S], length 0\n"
    text=line*3+line.replace("[S]","[S.]")+line.replace(".10.80:",".11.80:")
    assert diag.observed_connections(text,"192.0.2.10",80)==[(CLIENT,"mgmt0")]


@pytest.mark.parametrize("routes,gateway,pattern", [
    ([ROUTES[0]],None,"ambiguous or absent"),
    (ROUTES+[{"dev":"mgmt0","gateway":"192.0.2.2"}],None,"ambiguous"),
    (ROUTES,"203.0.113.1","directly connected"),
])
def test_route_advice_refuses_unknown_next_hop(routes,gateway,pattern):
    with pytest.raises(NodetoolsError,match=pattern):
        diag.route_advice("192.0.2.10",CLIENT,"mgmt0",gateway,INTERFACES,routes,RULES,80)


def test_unused_table_priority_and_gateway_override():
    routes=ROUTES+[{"table":10000},{"dev":"mgmt0","gateway":"192.0.2.2"}]
    rules=RULES+[{"priority":5000,"table":1234}]
    lines=diag.route_advice("192.0.2.10",CLIENT,"mgmt0","192.0.2.1",INTERFACES,routes,rules,80)
    assert "table 10001" in "\n".join(lines) and "pref 4999" in "\n".join(lines)


def test_ipv6_advice_uses_host_prefix_and_protocol_port():
    interfaces=[{"ifname":"mgmt0","flags":["UP"],"addr_info":[
        {"family":"inet6","local":"2001:db8:1::10","prefixlen":64}]}]
    lines=diag.route_advice("2001:db8:1::10","2001:db8:2::5","mgmt0",None,
                            interfaces,[{"dev":"mgmt0","gateway":"2001:db8:1::1"}],RULES,443)
    text="\n".join(lines)
    assert "ip -6 route add" in text and "2001:db8:2::5/128" in text
    assert "sport 443" in text


def test_diagnose_and_options_are_completed():
    assert completion.candidates(["nodevm","HGX001","diag"],2)==["diagnose"]
    assert "--capture" in completion.candidates(["nodevm","HGX001","diagnose","--cap"],3)


def test_https_custom_port_is_used_in_route_selector(site, capsys):
    site.expected_port=8443
    assert cli.main(["nodevm","HGX001","diagnose","https://192.0.2.10:8443/probe.iso",
                     "--client-ip",CLIENT,"--ingress","mgmt0"]) == 1
    assert "sport 8443" in capsys.readouterr().out


@pytest.mark.parametrize("ready", [True, False])
def test_capture_has_bounded_lifecycle_and_no_payload_output(monkeypatch, ready):
    clock=[0.0]
    calls=[]
    class Process:
        returncode=None
        def __init__(self,args,stdout,stderr,**kwargs):
            calls.append(args)
            assert not {"-A","-X","-w"} & set(args)
            stdout.write("2026-12-18 12:00:00.000001 mgmt0 In IP "
                         "198.51.100.7.10400 > 192.0.2.10.80: Flags [S], length 0\n")
            stderr.write(("listening on any\n" if ready else "") +
                         "1 packets captured\n0 packets dropped by kernel\n")
            stderr.flush()
        def poll(self):return self.returncode
        def send_signal(self,sig):self.returncode=0
        def wait(self,timeout=None):return self.returncode
    monkeypatch.setattr(diag.subprocess,"Popen",Process)
    monkeypatch.setattr(diag.time,"monotonic",lambda:clock[0])
    monkeypatch.setattr(diag.time,"sleep",lambda n:clock.__setitem__(0,clock[0]+max(n,0.001)))
    ctx=SimpleNamespace(remaining=lambda:10,options=SimpleNamespace(debug=False),
                        note=lambda *a,**k:None)
    if ready:
        assert diag.capture_connections(ctx,"192.0.2.10",80,0.01)==[(CLIENT,"mgmt0")]
    else:
        with pytest.raises(NodetoolsError,match="did not become ready"):
            diag.capture_connections(ctx,"192.0.2.10",80,0.01)
    assert len(calls)==1


def test_capture_respects_remaining_node_budget():
    ctx=SimpleNamespace(remaining=lambda:1)
    with pytest.raises(NodetoolsError,match="remaining node budget"):
        diag.capture_connections(ctx,"192.0.2.10",80,2)


def test_real_sanitized_packet_headers_and_recovery_evidence():
    import hashlib
    root=Path(__file__).resolve().parents[1]/"docs/hardware/smc/hgx/sys-822gs-nbrt/vm-evidence"
    record=json.loads((root/"recovery.json").read_text())
    assert diag.observed_connections((root/"incoming-syn.txt").read_text(),
                                     "192.0.2.10",80)==[(CLIENT,"mgmt0")]
    for case in record["experiments"]:
        assert case["task"]["TaskState"]=="Completed"
        assert case["mounted"]=={"Inserted":True,"ConnectedVia":"URI"}
        assert case["eject_http"]==200
    for line in (root/"SHA256SUMS").read_text().splitlines():
        digest,name=line.split("  ",1)
        assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest


def test_final_cleared_snapshot_replays_through_cli(tmp_path, monkeypatch, capsys):
    from nodetools_runtime.audit import redfish_snapshot
    from nodetools_runtime.core import runtime
    root=Path(__file__).resolve().parents[1]/"docs/hardware/smc/hgx/sys-822gs-nbrt/vm-evidence"
    snapshot=redfish_snapshot.load(root/"cleared-slots.redfish.json.gz")
    transport=redfish_snapshot.Replay(snapshot)
    transport.set_deadline=lambda value:None
    monkeypatch.setattr(runtime,"Redfish",lambda *a,**k:transport)
    monkeypatch.setattr(runtime,"Ipmi",lambda *a,**k:SimpleNamespace(set_deadline=lambda value:None))
    def forbidden(*a,**k):raise AssertionError("unexpected discovery or network")
    monkeypatch.setattr(runtime.scan,"load",forbidden)
    monkeypatch.setattr(requests.Session,"send",forbidden)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NODETOOLS_INVENTORY", str(tmp_path / "inventory.ini"))
    (tmp_path/"inventory.ini").write_text(DEFAULTS.replace("oem=dell","oem=smc")+
                                        "\n[compute:vars]\ngpu=b200\n[compute]\nHGX001 host=192.0.2.1\n")
    assert cli.main(["nodevm","HGX001"])==0
    out=capsys.readouterr().out
    assert out.count("inserted=false")==3 and "null" in out
    assert transport.requests==[(VM,200)]+[(VM+"/VirtualMedia"+str(i),200) for i in (1,2,3)]


def test_missing_bmc_media_status_does_not_hide_behind_http_success(site, monkeypatch, capsys):
    from nodetools_runtime.oem.vendors.smc.hgx.models import SmcRedfish
    monkeypatch.setattr(SmcRedfish,"vm",lambda *a,**k:[])
    assert invoke()==1
    out=capsys.readouterr().out
    assert "HTTP Range: PASS" in out and "complete usable media status" in out
