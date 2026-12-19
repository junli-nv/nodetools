import json
from unittest.mock import Mock

import pytest
from requests import Response
from requests.adapters import HTTPAdapter

from inventory_fixtures import DEFAULTS
from nodetools_runtime import cli
from nodetools_runtime.core import runtime, scan
from nodetools_runtime.errors import WriteRedirect
from nodetools_runtime.transport.redfish import Redfish


def intercept(monkeypatch, code):
    calls = []

    def send(self, request, **kwargs):
        calls.append(request)
        r = Response()
        r.request, r.url = request, request.url
        r.status_code = code if len(calls) == 1 else 200
        if len(calls) == 1 and 300 <= code < 400:
            r.headers["Location"] = "/redirect?token=private-marker"
        if code == 202:
            r.headers["Location"] = "/tasks/1"
        r._content = b"" if code == 204 else b"{}"
        r._content_consumed = True
        return r

    monkeypatch.setattr(HTTPAdapter, "send", send)
    return calls


@pytest.mark.parametrize("method", ["post", "patch", "delete"])
@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
def test_write_sent_once(monkeypatch, method, code):
    calls = intercept(monkeypatch, code)
    rf = Redfish("192.0.2.1", "fixture", "fixture")
    if method == "patch":
        rf.patch_location = "/tasks/old"
    with pytest.raises(WriteRedirect, match=str(code)) as exc:
        if method == "delete":
            rf.delete("/redfish/v1/test")
        else:
            getattr(rf, method)("/redfish/v1/test", {"value": 1})
    assert "private-marker" not in str(exc.value)
    assert len(calls) == 1 and calls[0].method == method.upper()
    if method == "delete":
        assert calls[0].body is None
    else:
        assert json.loads(calls[0].body) == {"value": 1}
    if method == "patch":
        assert rf.patch_location is None


def test_task_location_and_get(monkeypatch):
    rf = Redfish("192.0.2.1", "fixture", "fixture")
    intercept(monkeypatch, 202)
    assert rf.patch("/redfish/v1/test", {}) == (202, {})
    assert rf.patch_location == "/tasks/1"
    calls = intercept(monkeypatch, 302)
    rf.get("/redfish/v1/test")
    assert [r.method for r in calls] == ["GET", "GET"]


@pytest.mark.parametrize("code", [204, 307, 401, 403, 404, 500])
def test_clear_exit(monkeypatch, tmp_path, capsys, code):
    calls = intercept(monkeypatch, code)
    inv = tmp_path / "inventory.ini"
    inv.write_text(DEFAULTS + "[compute]\nfixture host=192.0.2.1 gpu=b300\n")
    monkeypatch.setattr(runtime, "Ipmi", lambda *a, **k: Mock(transport_errors=0))
    monkeypatch.setattr(scan, "load", lambda *a: None)
    rc = cli.main(["nodeeventlog", "fixture", "clear", "-i", str(inv)])
    out = capsys.readouterr()
    assert [r.method for r in calls] == ["POST"]
    assert rc == (0 if code == 204 else 1)
    if code != 204:
        assert "fixture" in out.out + out.err
        assert str(code) in out.out + out.err
