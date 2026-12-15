from inventory_fixtures import DEFAULTS
from http.client import RemoteDisconnected
from types import SimpleNamespace

import pytest
import requests
from urllib3.exceptions import ProtocolError

from nodetools_runtime.errors import TransportError
from nodetools_runtime.transport import redfish


def disconnected():
    return requests.ConnectionError(ProtocolError(
        "Connection aborted.", RemoteDisconnected("private-detail")))


def response(body=None):
    return SimpleNamespace(status_code=200, ok=True, headers={"ETag": '"v1"'},
                           json=lambda: body or {"PowerState": "On"})


@pytest.mark.parametrize("follow", [True, False])
def test_get_recovers_with_fresh_pool_and_remaining_budget(monkeypatch, follow):
    client = redfish.Redfish("example.test", "u", "p")
    now = [10.0]
    monkeypatch.setattr(redfish.time, "monotonic", lambda: now[0])
    client.set_deadline(15.0)
    calls, closes = [], []
    def get(url, **kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            now[0] += 2
            raise disconnected()
        return response()
    monkeypatch.setattr(client._session, "get", get)
    monkeypatch.setattr(client._session, "close", lambda: closes.append(True))
    assert client.get_raw("/redfish/v1/Systems/1", follow_redirects=follow)[0] == 200
    assert len(calls) == 2 and closes == [True]
    assert [call["timeout"].total for call in calls] == [5, 3]
    assert all(call.get("allow_redirects", True) == follow for call in calls)
    assert client.read_error is None and client.transport_errors == 1
    assert client._session.auth == ("u", "p")
    assert client._etags[client.url("/redfish/v1/Systems/1")] == '"v1"'


def test_persistent_disconnect_stops_after_one_retry(monkeypatch):
    client = redfish.Redfish("example.test", "u", "private-password")
    calls = []
    def get(*args, **kwargs):
        calls.append(True)
        raise disconnected()
    monkeypatch.setattr(client._session, "get", get)
    with pytest.raises(TransportError, match="remote end closed") as error:
        client.get("/redfish/v1/Systems/1")
    assert len(calls) == 2 and client.transport_errors == 2
    assert "private" not in str(error.value)


def test_no_retry_after_deadline(monkeypatch):
    client = redfish.Redfish("example.test", "u", "p")
    now, calls = [0.0], []
    monkeypatch.setattr(redfish.time, "monotonic", lambda: now[0])
    client.set_deadline(1.0)
    def get(*args, **kwargs):
        calls.append(True)
        now[0] = 2.0
        raise disconnected()
    monkeypatch.setattr(client._session, "get", get)
    assert client.get("/redfish/v1/Systems/1") is None
    assert len(calls) == 1
    assert client.read_error.abort_node


@pytest.mark.parametrize("error", [
    requests.ConnectionError("refused"),
    requests.ReadTimeout("timeout"),
    requests.exceptions.SSLError("TLS failed"),
])
def test_other_errors_are_not_retried(monkeypatch, error):
    client = redfish.Redfish("example.test", "u", "p")
    calls = []
    def get(*args, **kwargs):
        calls.append(True)
        raise error
    monkeypatch.setattr(client._session, "get", get)
    assert client.get_raw("/redfish/v1/Systems/1") == (None, None)
    assert len(calls) == 1 and client.transport_errors == 1


@pytest.mark.parametrize("method", ["post", "patch"])
def test_writes_are_not_retried(monkeypatch, method):
    client = redfish.Redfish("example.test", "u", "p")
    calls = []
    def write(*args, **kwargs):
        calls.append(True)
        raise disconnected()
    monkeypatch.setattr(client._session, method, write)
    with pytest.raises(TransportError):
        getattr(client, method)("/redfish/v1/Systems/1", {})
    assert len(calls) == 1


@pytest.mark.parametrize("bulk", [False, True])
def test_nodepower_cli_disconnect_recovery(tmp_path, monkeypatch, capsys, bulk):
    from urllib.parse import urlsplit
    from nodetools_runtime import cli

    inventory = tmp_path / "inventory.ini"
    inventory.write_text(DEFAULTS + "[compute]\nrecover host=192.0.2.1\n"
                         "broken host=192.0.2.2\n")
    calls = {}
    def get(session, url, **kwargs):
        parsed = urlsplit(url)
        key = (parsed.hostname, parsed.path)
        calls[key] = calls.get(key, 0) + 1
        if parsed.path == "/redfish/v1/Systems":
            return response({"Members": [{"@odata.id": "/redfish/v1/Systems/1"}]})
        assert parsed.path == "/redfish/v1/Systems/1"
        if parsed.hostname == "192.0.2.2" or calls[key] == 1:
            raise disconnected()
        return response()
    monkeypatch.setattr(requests.Session, "get", get)
    selector = "recover,broken" if bulk else "recover"
    result = cli.main(["nodepower", selector, "--backend", "redfish",
                       "-i", str(inventory), "--jobs", "2"])
    captured = capsys.readouterr()
    assert result == (1 if bulk else 0)
    assert "recover: On" in captured.out.splitlines()
    assert calls[("192.0.2.1", "/redfish/v1/Systems/1")] == 2
    if bulk:
        assert calls[("192.0.2.2", "/redfish/v1/Systems/1")] == 2
        assert "broken:" in captured.out + captured.err
        assert "remote end closed" in captured.out
    assert "private-detail" not in captured.out + captured.err
