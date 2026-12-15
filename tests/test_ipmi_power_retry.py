from inventory_fixtures import DEFAULTS
import subprocess
from types import SimpleNamespace

import pytest

from nodetools_runtime.errors import TransportError, TransportTimeout
from nodetools_runtime.transport import ipmi


@pytest.fixture
def clock(monkeypatch):
    state = SimpleNamespace(now=0.0, sleeps=[])
    def sleep(seconds):
        state.sleeps.append(seconds)
        state.now += seconds
    monkeypatch.setattr(ipmi, "time", SimpleNamespace(
        monotonic=lambda: state.now, sleep=sleep))
    return state


@pytest.mark.parametrize("detail", [
    "Unable to get Chassis Power Status",
    "Get Device ID command failed\nNo valid response received",
    "BMC busy",
])
def test_status_recovers_from_transient_failure(detail, monkeypatch, clock):
    client = ipmi.Ipmi("bmc.test", "u", "secret", tool="ipmitool")
    calls = []
    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return SimpleNamespace(returncode=1 if len(calls) < 3 else 0,
                               stderr=detail, stdout="Chassis Power is on\n")
    monkeypatch.setattr(ipmi.subprocess, "run", run)
    assert client.power("status") == "Chassis Power is on\n"
    assert len(calls) == 3
    assert clock.sleeps == [.25, .5]
    assert client.transport_errors == 2
    assert all(argv[-6:] == ["-N", "2", "-R", "1", "power", "status"]
               and kwargs["timeout"] == 10 for argv, kwargs in calls)


@pytest.mark.parametrize("action", ["on", "off", "reset", "cycle"])
def test_writes_are_never_retried(action, monkeypatch, clock):
    calls = []
    def run(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=1, stdout="",
                               stderr="Unable to get Chassis Power Status")
    monkeypatch.setattr(ipmi.subprocess, "run", run)
    with pytest.raises(TransportError):
        ipmi.Ipmi("bmc.test", "u", "secret", tool="ipmitool").power(action)
    assert len(calls) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize("detail", [
    "RAKP 2 message indicates an error: unauthorized name",
    "Invalid password; Unable to get Chassis Power Status",
    "insufficient privilege; Get Device ID command failed",
    "ipmitool failed to start: missing",
])
def test_permanent_failures_are_not_retried(detail, monkeypatch, clock):
    calls = []
    def run(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=1, stdout="", stderr=detail)
    monkeypatch.setattr(ipmi.subprocess, "run", run)
    with pytest.raises(TransportError):
        ipmi.Ipmi("bmc.test", "u", "secret", tool="ipmitool").power("status")
    assert len(calls) == 1
    assert not clock.sleeps


def test_retry_clamps_to_node_budget_and_preserves_timeout(monkeypatch, clock):
    client = ipmi.Ipmi("bmc.test", "u", "secret", tool="ipmitool")
    client.set_deadline(1)
    budgets = []
    def run(argv, **kwargs):
        budgets.append(kwargs["timeout"])
        if len(budgets) == 1:
            clock.now += .5
            return SimpleNamespace(returncode=1, stdout="",
                                   stderr="No valid response received")
        clock.now += kwargs["timeout"]
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
    monkeypatch.setattr(ipmi.subprocess, "run", run)
    with pytest.raises(TransportTimeout, match="after 2 attempt"):
        client.power("status")
    assert budgets == [1, .25]
    assert clock.now == 1
    assert clock.sleeps == [.25]


@pytest.mark.parametrize("backend", [[], ["--backend", "ipmi"]])
@pytest.mark.parametrize("json_output", [False, True])
def test_cli_bulk_retry_keeps_every_node(backend, json_output, tmp_path, monkeypatch, capsys):
    import json
    import time
    from nodetools_runtime import cli
    from nodetools_runtime.transport.redfish import Redfish

    inventory = tmp_path / "inventory.ini"
    inventory.write_text(DEFAULTS + "[compute]\n" + "".join(
        f"HGX{n} host=192.0.2.{n - 389}\n" for n in range(390, 444)))
    calls = {}
    closed = []
    def run(argv, **kwargs):
        address = argv[argv.index("-H") + 1]
        count = calls[address] = calls.get(address, 0) + 1
        assert argv[-2:] == ["power", "status"]
        assert 0 < kwargs["timeout"] <= 10
        failed = address == "192.0.2.26" or (address == "192.0.2.1" and count == 1)
        return SimpleNamespace(returncode=int(failed), stdout="Chassis Power is on\n",
                               stderr="Unable to get Chassis Power Status")
    def unexpected_redfish(*args, **kwargs):
        pytest.fail("IPMI selection must not silently switch to Redfish")
    original_close = Redfish.close
    def close(self):
        closed.append(self.address)
        original_close(self)
    monkeypatch.setattr(ipmi, "time", SimpleNamespace(monotonic=time.monotonic,
                                                     sleep=lambda seconds: None))
    monkeypatch.setattr(ipmi, "find_ipmitool", lambda: "ipmitool")
    monkeypatch.setattr(ipmi.subprocess, "run", run)
    monkeypatch.setattr(Redfish, "get", unexpected_redfish)
    monkeypatch.setattr(Redfish, "close", close)
    args = ["nodepower", "HGX[390-443]", "status", "-i", str(inventory),
            "--jobs", "24", *backend]
    if json_output:
        args.append("--json")
    assert cli.main(args) == 1
    output = capsys.readouterr()
    assert len(calls) == len(closed) == len(set(closed)) == 54
    assert calls["192.0.2.1"] == 2
    assert calls["192.0.2.26"] == 3
    assert sum(calls.values()) == 57
    if json_output:
        records = [json.loads(line) for line in output.out.splitlines()]
        assert len(records) == 54
        by_node = {r["node"]: r for r in records}
        assert len(by_node) == 54
        assert by_node["HGX390"]["power_state"] == "on"
        assert by_node["HGX415"]["error"]
        assert sum(r["power_state"] == "on" for r in records) == 53
    else:
        lines = output.out.splitlines()
        assert len(lines) == 54
        assert len({line.split(":")[0] for line in lines}) == 54
        assert sum(line.endswith(": On") for line in lines) == 53
    assert "after 3 attempt" in output.out
    assert "--backend redfish" in output.out


def test_status_recovers_after_process_timeout(monkeypatch, clock):
    client = ipmi.Ipmi("bmc.test", "u", "secret", tool="ipmitool")
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return SimpleNamespace(returncode=0, stdout="Chassis Power is off\n")
    monkeypatch.setattr(ipmi.subprocess, "run", run)
    assert client.power("status") == "Chassis Power is off\n"
    assert len(calls) == 2


def test_expired_status_does_not_launch_process(monkeypatch, clock):
    client = ipmi.Ipmi("bmc.test", "u", "secret", tool="ipmitool")
    client.set_deadline(-1)
    monkeypatch.setattr(ipmi.subprocess, "run",
                        lambda *a, **k: pytest.fail("expired node launched IPMI"))
    with pytest.raises(TransportTimeout, match="deadline exceeded"):
        client.power("status")
    assert not clock.sleeps
