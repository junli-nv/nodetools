from inventory_fixtures import DEFAULTS
import time
import types

import pytest

from nodetools_runtime.errors import TransportError
from nodetools_runtime.transport.ipmi import Ipmi
from nodetools_runtime.transport.redfish import Redfish


def test_redfish_expired_skips_request(monkeypatch):
    client = Redfish("10.0.0.1", "u", "p", timeout=10)
    client.set_deadline(time.monotonic() - 1)

    def boom(*a, **k):
        raise AssertionError("request must not be issued past the deadline")

    monkeypatch.setattr(client._session, "get", boom)
    assert client.get_raw("/redfish/v1") == (None, None)
    assert client.get("/redfish/v1") is None


def test_redfish_timeout_clamped_to_remaining():
    client = Redfish("10.0.0.1", "u", "p", timeout=10)
    client.set_deadline(time.monotonic() + 5)
    budget = client._timeout()
    assert 4.5 <= budget.total <= 5.001
    assert budget.connect_timeout <= 3.0


def test_redfish_timeout_without_deadline():
    client = Redfish("10.0.0.1", "u", "p", timeout=10)
    assert client._timeout() == (3.0, 10)


def test_ipmi_expired_raises(monkeypatch):
    client = Ipmi("10.0.0.1", "u", "p", tool="/bin/true")
    client.set_deadline(time.monotonic() - 1)

    def boom(*a, **k):
        raise AssertionError("ipmitool must not run past the deadline")

    monkeypatch.setattr("nodetools_runtime.transport.ipmi.subprocess.run", boom)
    with pytest.raises(TransportError):
        client.sdr("Fan")


def test_ipmi_timeout_clamped_to_remaining(monkeypatch):
    client = Ipmi("10.0.0.1", "u", "p", timeout=10, tool="/bin/true")
    client.set_deadline(time.monotonic() + 4)
    seen = {}

    def fake_run(argv, **kwargs):
        seen["timeout"] = kwargs["timeout"]
        return types.SimpleNamespace(returncode=0, stdout="")

    monkeypatch.setattr(
        "nodetools_runtime.transport.ipmi.subprocess.run", fake_run
    )
    client.sdr("Fan")
    assert seen["timeout"] <= 4.001
    assert seen["timeout"] > 0


def test_redfish_counts_transport_errors(monkeypatch):
    import requests

    client = Redfish("10.0.0.1", "u", "p", timeout=10)

    def boom(*a, **k):
        raise requests.ConnectionError("refused")

    monkeypatch.setattr(client._session, "get", boom)
    assert client.get_raw("/redfish/v1") == (None, None)
    assert client.transport_errors == 1


def test_ipmi_counts_transport_errors(monkeypatch):
    client = Ipmi("10.0.0.1", "u", "p", tool="/bin/true")

    def boom(*a, **k):
        return types.SimpleNamespace(returncode=1, stdout="", stderr="")

    monkeypatch.setattr("nodetools_runtime.transport.ipmi.subprocess.run", boom)
    with pytest.raises(TransportError):
        client.run("power", "status")
    assert client.transport_errors == 1



def test_status_redfish_timeout_is_reported(monkeypatch):
    import requests
    from nodetools_runtime.errors import TransportTimeout
    from nodetools_runtime.subjects.common import resource

    client = Redfish("10.0.0.1", "u", "p")

    def silent(*args, **kwargs):
        raise requests.ReadTimeout()

    monkeypatch.setattr(client._session, "get", silent)
    device = types.SimpleNamespace(redfish=client)
    with pytest.raises(TransportTimeout, match="Redfish GET timed out"):
        resource(device, "/redfish/v1/Systems/1", required=True)


def test_status_ipmi_timeout_is_reported_without_command_args(monkeypatch):
    import subprocess
    from nodetools_runtime.errors import TransportTimeout
    from nodetools_runtime.oem.base import Oem

    client = Ipmi("10.0.0.1", "u", "private-example", tool="/bin/true")

    def silent(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    monkeypatch.setattr("nodetools_runtime.transport.ipmi.subprocess.run", silent)
    with pytest.raises(TransportTimeout, match="IPMI request timed out") as error:
        Oem().power(types.SimpleNamespace(name="cp-01", ipmi=client), "status")
    assert "private-example" not in str(error.value)


def test_ctrl_c_exits_sensor_query_without_waiting_or_traceback(tmp_path):
    import signal
    import subprocess
    import sys

    inventory = tmp_path / "inventory.ini"
    inventory.write_text(DEFAULTS + "[compute]\ncp-01 127.0.0.1\n")
    script = """
import concurrent.futures
import sys
import time
from nodetools_runtime import cli

class BlockedRunner:
    def __init__(self, capability, options):
        pass

    def stream(self, hosts):
        with concurrent.futures.ThreadPoolExecutor() as pool:
            future = pool.submit(time.sleep, 30)
            print("query started", flush=True)
            future.result()
            yield {}

cli.operations.Runner = BlockedRunner
sys.exit(cli.main(["nodepsu", "-i", sys.argv[1], "cp-01"]))
"""
    with subprocess.Popen(
        [sys.executable, "-c", script, str(inventory)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as proc:
        try:
            assert proc.stdout.readline().strip() == "query started"
            proc.send_signal(signal.SIGINT)
            output, errors = proc.communicate(timeout=2)
            assert proc.returncode == 130
            assert output == ""
            assert errors == "nodetools: interrupted\n"
        finally:
            if proc.poll() is None:
                proc.kill()


def test_redfish_patch_uses_the_etag_of_the_requested_parent(monkeypatch):
    from types import SimpleNamespace

    from nodetools_runtime.transport.redfish import Redfish

    reads, writes = [], []
    requests = Redfish("example.test", None, None)

    def load(url, **kwargs):
        reads.append(url)
        headers = {"ETag": '"parent-revision"'} if url.endswith("/Bios") else {}
        return SimpleNamespace(ok=True, status_code=200, headers=headers, text="{}", json=dict)

    def patch(url, **kwargs):
        writes.append((url, kwargs.get("headers")))
        return SimpleNamespace(status_code=412, json=dict)

    monkeypatch.setattr(requests._session, "get", load)
    monkeypatch.setattr(requests._session, "patch", patch)
    parent = "/redfish/v1/Systems/1/Bios"
    settings = parent + "/Settings"
    try:
        requests.get(parent)
        requests.get(settings)
        assert requests.patch(settings, {"Attributes": {}}, etag_source=parent)[0] == 412
        assert writes == [(requests.url(settings), {"If-Match": '"parent-revision"'})]
    finally:
        requests.close()


def test_redfish_debug_shows_connection_status_and_path(monkeypatch, capsys):
    from requests import Response

    client = Redfish("example.test", "private-user", "private-password")
    response = Response()
    response.status_code = 200
    response._content = b'{"Version":"private-body"}'
    monkeypatch.setattr(client._session, "get", lambda *args, **kwargs: response)
    path = "https://private-user:private-password@example.test/redfish/v1/Systems?secret=private-query"

    try:
        assert client.get(path) == {"Version": "private-body"}
        assert capsys.readouterr().err == ""
        client.debug_label = "shelf-01"
        client.get(path)
        client.trace_source("FW_PMC", path, "Version")
        captured = capsys.readouterr()
        assert captured.out == ""
        assert captured.err.splitlines() == [
            "[redfish:shelf-01] curl -k -s --user private-user --globoff -L -H 'Accept: application/json' 'https://example.test/redfish/v1/Systems?secret=[redacted]'",
            "[redfish:shelf-01] GET '/redfish/v1/Systems' HTTP 200",
            "[redfish:shelf-01] source 'FW_PMC' <- '/redfish/v1/Systems' field=Version",
        ]
    finally:
        client.close()


def test_command_backend_debug_hides_passwords(monkeypatch, capsys):
    from types import SimpleNamespace

    from nodetools_runtime.commands import console
    from nodetools_runtime.transport import ipmi
    from nodetools_runtime.oem.vendors.dell.hgx import racadm

    monkeypatch.setattr(ipmi.subprocess, "run",
                        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="payload"))
    target = "bmc.example.test"
    auth = ("private-user", "private-password")
    ipmi_client = ipmi.Ipmi(target, *auth, tool="ipmitool")
    racadm_client = racadm.Racadm(target, *auth, tool="racadm")
    ipmi_client.debug_label = racadm_client.debug_label = "tray-01"

    assert ipmi_client.run("chassis", "status") == "payload"
    assert racadm_client.run("get", "bios") == "payload"
    console._activate_argv(SimpleNamespace(ipmi=ipmi_client))

    output = capsys.readouterr()
    assert output.out == ""
    assert "[ipmi:tray-01] ipmitool chassis exit=0" in output.err
    assert "[racadm:tray-01] get exit=0" in output.err
    credentials = f"address={target!r} user={auth[0]!r}"
    assert auth[1] not in output.err
    assert "[ipmi:tray-01] ipmitool -I lanplus -H bmc.example.test -U private-user -E -N 2 -R 1 chassis status" in output.err
    assert f"[racadm:tray-01] get {credentials}" in output.err
    assert "[ipmi:tray-01] ipmitool -I lanplus -H bmc.example.test -U private-user -E -C 17 -N 5 -R 5 sol activate usesolkeepalive" in output.err
    assert "payload" not in output.err


def test_redfish_timeout_defaults_and_inventory_precedence(tmp_path):
    from nodetools_runtime.commands import context
    from nodetools_runtime import cli
    from nodetools_runtime.core import runtime
    from nodetools_runtime.commands.arguments import parse_args
    from nodetools_runtime.core.inventory import Inventory

    path = tmp_path / "inventory.ini"
    hosts = (
        DEFAULTS + "[compute]\n"
        "global ansible_host=192.0.2.10\n"
        "grouped ansible_host=192.0.2.11\n"
        "single ansible_host=192.0.2.12 redfish_timeout=17 redfish_connect_timeout=5\n"
        "[slow]\ngrouped\nsingle\n"
        "[slow:vars]\nredfish_timeout=12\nredfish_connect_timeout=4\n"
    )

    def timeouts(host, *flags):
        inventory = Inventory.from_file(str(path))
        args = parse_args(["nodefan", host, *flags])
        options = context.Options(args)
        context._apply_defaults(options, inventory, args)
        device = runtime.build_device(inventory.hosts[host], options,
                                      apply_deadline=False, load_profile=False)
        try:
            return device.redfish._timeout(), device.ipmi.timeout
        finally:
            device.close()

    path.write_text(hosts, encoding="utf-8")
    assert timeouts("global") == ((3.0, 8), 10)
    path.write_text("[nodehealth:defaults]\ntimeout=11\n" + hosts, encoding="utf-8")
    assert timeouts("global") == ((3.0, 11), 11)
    path.write_text("[nodehealth:defaults]\ntimeout=11\nredfish_timeout=9\nredfish_connect_timeout=2\n" + hosts,
                    encoding="utf-8")
    assert timeouts("global") == ((2, 9), 11)
    assert timeouts("grouped") == ((4, 12), 11)
    assert timeouts("single") == ((5, 17), 11)
    assert timeouts("single", "--timeout", "2") == ((2, 2), 2)


@pytest.mark.parametrize(("use_env", "password"), [(False, "-E"), (False, "a b"), (True, "a b")])
def test_ipmi_debug_command_matches_actual_power_argv(use_env, password, monkeypatch, capsys):
    import shlex
    from types import SimpleNamespace

    client = Ipmi("bmc.example.test", "operator", password, tool="ipmitool", use_env=use_env)
    client.debug_label = "tray-01"
    launched = []

    def run(argv, **kwargs):
        launched.append(argv)
        return SimpleNamespace(stdout="Chassis Power is on\n", returncode=0)

    monkeypatch.setattr("nodetools_runtime.transport.ipmi.subprocess.run", run)
    assert client.power("status").strip() == "Chassis Power is on"
    line = capsys.readouterr().err.splitlines()[0]
    args = shlex.split((line[len("[ipmi:tray-01] "):] if line.startswith("[ipmi:tray-01] ") else line))
    assert "-E" in args and "-P" not in args and "IPMI_PASSWORD=" not in line
    if use_env:
        assert args == launched[0]
    else:
        pos = launched[0].index("-P")
        assert launched[0][pos + 1] == password
        assert args == launched[0][:pos] + ["-E"] + launched[0][pos + 2:]
    assert args[-2:] == ["power", "status"]


def test_ipmi_failure_reports_stderr_without_repeating_password(monkeypatch):
    from types import SimpleNamespace
    from nodetools_runtime.errors import TransportError

    client = Ipmi("bmc.example.test", "operator", "fixture-secret", tool="ipmitool")
    monkeypatch.setattr("nodetools_runtime.transport.ipmi.subprocess.run",
                        lambda *args, **kwargs: SimpleNamespace(
                            stdout="", returncode=1,
                            stderr="Get Device ID command failed\nNo valid response received\nfixture-secret"))
    with pytest.raises(TransportError, match="Get Device ID command failed No valid response received") as error:
        client.power("status")
    assert "fixture-secret" not in str(error.value)
