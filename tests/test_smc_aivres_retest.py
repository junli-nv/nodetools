"""Keep the six hardware/firmware BIOS previews reproducible without BMC access."""
import json
from pathlib import Path
import pytest
from nodetools_runtime.commands import context
from nodetools_runtime import cli, oem
from nodetools_runtime.audit import redfish_snapshot
from nodetools_runtime.core import runtime
from nodetools_runtime.commands.arguments import parse_args
from nodetools_runtime.core.inventory import Host

ROOT = Path(__file__).resolve().parents[1] / "docs/hardware"

def samples():
    for vendor, model in (("smc", "sys-822gs-nb3rt"), ("aivres", "kr9288-x3")):
        directory = ROOT / vendor / "hgx" / model / "redfish-archives"
        detail = json.loads(next((directory / "manifests/compute").glob("*.json")).read_text())
        for sample in detail["samples"]:
            if sample.get("site_retest") == "2026-12-16":
                yield directory / sample["file"], sample["bios_opt_preview"]

SAMPLES = list(samples())

def test_all_six_firmware_bios_combinations_have_replay():
    assert len(SAMPLES) == 6

@pytest.mark.parametrize("path,expected", SAMPLES, ids=lambda item: item.name if isinstance(item, Path) else None)
def test_archived_bios_opt_preview(path, expected, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("BIOS replay attempted network or subprocess access")
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("subprocess.Popen", forbidden)
    data = redfish_snapshot.load(path)
    transport = redfish_snapshot.Replay(data)
    host = Host("snapshot", "snapshot", data["device"], ["compute"])
    options = context.Options(parse_args(["nodebios", "snapshot", "opt", "--dry-run"]))
    device = runtime.build_device(host, options, apply_deadline=False, load_profile=False,
                                  redfish_factory=lambda *a, **kw: transport,
                                  ipmi_factory=lambda *a, **kw: None)
    try:
        device.odm = oem.for_device(device, configured_read=True)
        lines = device.odm.bios_opt(device, dry_run=True)
        # The manifest describes the historical site run. Check today's policy separately.
        if "smc" in path.parts:
            assert expected["rows"] == 9
            assert len(lines) == 6
            targets = {
                "WorkloadProfile": "Disabled", "SNC": "Disabled",
                "IntelVirtualizationTechnology": "Disabled",
                "PowerPerformanceTuning": "OS Controls EPB", "LatencyOptimizedMode": "Enabled",
            }
        else:
            assert expected["rows"] == 12
            assert len(lines) == 10
            targets = {
                "SocketMpLinkConfig.SNC": "Disabled", "SocketProcessorCoreConfig.VMX": "Disabled",
                "SocketCommonRcConfig.Numa": "Enabled", "SocketCommonRcConfig.Virtual Numa": "Disabled",
                "SocketPowerManagementConfig.Latency Optimized Mode": "Enabled",
                "SocketProcessorCoreConfig.Hardware Prefetcher": "Enabled",
                "SocketMpLinkConfig.KTI Prefetch": "Auto",
            }
        assert {line.split(": ")[1]: line.rsplit("target=", 1)[1]
                for line in lines if ": active=" in line} == targets
        assert any("preview" in line.lower() for line in lines)
        assert [p for p, _ in transport.requests] == expected["requests"]
        assert not transport.missing and not transport.failed
    finally:
        device.close()
