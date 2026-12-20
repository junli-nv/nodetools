"""Run the documented analysis on synthetic logs, without device access."""
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
GUIDE = (DOCS / "LOG-ANALYSIS.md").read_text(encoding="utf-8")


def blocks(text):
    return re.findall(r"^```bash\n(.*?)^```", text, re.M | re.S)


def recipe(command, vendor="SMC", index=0):
    section = GUIDE.split("\n## " + vendor + "\n")[1].split("\n## ")[0]
    code = blocks(section.split("\n### " + command + "\n")[1].split("\n### ")[0])[index]
    return code.split("\n\n", 1)[1] if not index else code


def run(tmp, code, **env):
    if not (tmp / "nodetools").exists():
        (tmp / "nodetools").symlink_to(ROOT / "nodetools")
    return subprocess.run(["bash", "-o", "pipefail", "-c", code], cwd=tmp, timeout=20,
                          env={"PATH": os.environ["PATH"], "LC_ALL": "C", **env},
                          capture_output=True, text=True)


def check(tmp, code):
    result = run(tmp, code)
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_bios_mixed_population(tmp_path):
    path = tmp_path / "bios.txt"
    path.write_text("".join(f"n{i:03}: Mode={'On' if i < 499 else 'Off'}\nn{i:03}: BootMode=Auto\n"
                            for i in range(1, 501)))
    out = check(tmp_path, recipe("nodebios"))
    assert "n[499-500]" in out and "Mode=Off" in out and "BootMode" not in out
    path.write_text("n1: Mode=On\nn1: Turbo=On\nn2: Mode=Off\n")
    out = check(tmp_path, recipe("nodebios", index=1))
    assert "<missing> (1): n2" in out and "'Off' (1): n2" in out
    path.write_text('n1: Setup."Boot Mode": UEFI\nn2: Setup."Boot Mode": Legacy\n')
    out = check(tmp_path, recipe("nodebios", "Aivres / KAYTUS"))
    assert 'Setup."Boot Mode"' in out and "Legacy" in out and "UEFI" in out


def test_fan_ids_and_silent_hosts(tmp_path):
    (tmp_path / "fan.txt").write_text("n1: 1,A,5000,OK\nn2: 1,A,5020,OK\nn1: 2,B,50%,OK\n")
    out = check(tmp_path, recipe("nodefan"))
    assert "5000" not in out and "5020" not in out and "50%" not in out
    assert "n1\n---------------\n1\n2" in out and "n2\n---------------\n1" in out
    (tmp_path / "expected.txt").write_text("n1\nn2\nn3\nn4\n")
    with (tmp_path / "fan.txt").open("a") as f:
        f.write("n3: ERROR timeout\n")
    code = blocks(GUIDE)[1].split("\n", 1)[1]
    assert check(tmp_path, code).splitlines() == ["NO_ROWS n3", "NO_ROWS n4"]


def test_power_and_firmware(tmp_path):
    (tmp_path / "psu.txt").write_text(
        "n1: 5,Critical,out=0W\nn2: 5,Critical,out=0W\nn1: 6,OK,out=99W\n"
        "n2: 6,OK,out=100W\nn1: 7,OK,in=132W\n")
    out = check(tmp_path, recipe("nodepsu"))
    assert out.count("Critical") == 2 and "99W" in out and "100W" not in out
    assert "NO_OUTPUT_READING" in out and "132W" in out
    (tmp_path / "fw.txt").write_text("n1: GPU_0 1\nn1: GPU_1 1\nn2: GPU_0 1\nn2: GPU_1 2\n")
    out = check(tmp_path, recipe("nodeinventory"))
    assert "n2\n---------------\nGPU_0 1\nGPU_1 2" in out


def test_snapshot_evidence(tmp_path):
    zh, en = [blocks((DOCS / name).read_text(encoding="utf-8"))
              for name in ("TROUBLESHOOTING.md", "TROUBLESHOOTING.en.md")]
    assert zh == en
    root = "/redfish/v1/Chassis/System.Embedded.1/"
    records = {root+"PowerSubsystem": {"PowerSupplyRedundancy": [{"RedundancyType": "Failover"}]}}

    def read(role):
        data = {k: {"status": 200, "body": v} for k, v in records.items()}
        (tmp_path / "snap.json").write_text(json.dumps({"resources": data}))
        return run(tmp_path, zh[0], SNAPSHOT="snap.json", ROLE=role)

    assert read("dell").returncode != 0
    records[root+"ThermalSubsystem"] = {"FanRedundancy": [{"RedundancyType": "N+1"}]}
    records[root+"ThermalSubsystem/Oem/Dell/DellFanBoards"] = {
        "Members": [{"Name": "Cooling1", "Status": {"Health": "Critical"}}]}
    r = read("dell")
    assert r.returncode == 0 and "Cooling1 Critical" in r.stdout and "Failover" not in r.stdout
    rows = [{"MetricProperty": "/GPU_1/Ports/2/"+k, "MetricValue": v} for k, v in
            zip("RXBytes TXBytes EffectiveError SymbolErrors LinkDownedCount LinkDownReasonCode".split(),
                (0, 33, 0, 0, 1, "unplanned"))]
    records["/redfish/v1/TelemetryService/MetricReports/HGX_ProcessorPortMetrics_0"] = {"MetricValues": rows}
    r = read("gb200")
    assert r.returncode == 0 and "/GPU_1/Ports/2/LinkDownedCount\t1" in r.stdout
    assert "RXBytes\t0" in r.stdout and "unplanned" in r.stdout
    rows.pop()
    assert read("gb200").returncode != 0
