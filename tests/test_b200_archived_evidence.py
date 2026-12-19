"""Real B200 samples, without claiming full platform certification."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from nodetools_runtime.audit import batch_audit, redfish_snapshot
from nodetools_runtime.commands import context
from nodetools_runtime import cli
from nodetools_runtime.core import runtime
from nodetools_runtime.commands.arguments import parse_args
from nodetools_runtime.core.inventory import Host

ROOT = Path(__file__).resolve().parents[1] / "docs/hardware/smc/hgx/sys-822gs-nbrt/redfish-archives"
MANIFEST = json.loads((ROOT / "manifests/compute/sys-822gs-nbrt.json").read_text())
CASES = [(s, r) for s in MANIFEST["samples"] for r in s["observed_replays"]]


def prepare(sample, observed, monkeypatch):
    snapshot = redfish_snapshot.load(ROOT / sample["file"])
    transport = redfish_snapshot.Replay(snapshot)
    monkeypatch.setattr(runtime, "Redfish", lambda *a, **k: transport)
    def forbidden(*a, **k):
        pytest.fail("Unexpected discovery or IPMI in observed B200 direct read")
    monkeypatch.setattr(runtime.scan, "load", forbidden)
    monkeypatch.setattr(runtime, "Ipmi", lambda *a, **k: SimpleNamespace(run=forbidden))
    host = Host("sample", "192.0.2.1", snapshot["device"], ["compute"])
    options = context.Options(parse_args([observed["command"], host.name]))
    options.timeout, options.node_timeout = 5, None
    return snapshot, transport, host, runtime.Runner(observed["capability"], options)


@pytest.mark.parametrize("sample,observed", CASES,
                         ids=[s["state"]+"-"+r["capability"] for s, r in CASES])
def test_b200_observed_production_contract(sample, observed, monkeypatch):
    snapshot, transport, host, runner = prepare(sample, observed, monkeypatch)
    result = runner._one(host)
    assert result["error"] is None
    assert len(result["readings"]) == observed["readings"]
    assert transport.requests == [(p, 200) for p in observed["exact_get_paths"]]
    assert batch_audit.validate(result, observed["readings"]) == observed["acceptance"]
    system = snapshot["resources"]["/redfish/v1/Systems/1"]["body"]
    manager = snapshot["resources"]["/redfish/v1/Managers/1"]["body"]
    assert system["Model"] == MANIFEST["model"]
    assert manager["FirmwareVersion"] == sample["bmc_version"]
    if sample["state"] == "absent-fans":
        assert system["PowerState"] == "Off"
        if observed["capability"] == "fan":
            assert all(r["value"] == "NA" and r["health"] == "Absent"
                       for r in result["readings"])
        else:
            assert all(r["output_watts"] == 0 for r in result["readings"])


def test_b200_fan_zero_and_alarm_are_preserved(monkeypatch):
    sample, observed = next((s, r) for s, r in CASES
                            if s["state"] == "active" and r["capability"] == "fan")
    snapshot, _, host, runner = prepare(sample, observed, monkeypatch)
    snapshot = copy.deepcopy(snapshot)
    member = snapshot["resources"][observed["exact_get_paths"][0]]["body"]["Members"][0]
    member["SpeedPercent"]["SpeedRPM"] = 0
    member["Status"]["Health"] = "Critical"
    transport = redfish_snapshot.Replay(snapshot)
    monkeypatch.setattr(runtime, "Redfish", lambda *a, **k: transport)
    result = runner._one(host)
    assert result["error"] is None
    assert result["readings"][0]["value"] == 0
    assert result["readings"][0]["health"] == "Critical"
    assert transport.requests == [(observed["exact_get_paths"][0], 200)]
