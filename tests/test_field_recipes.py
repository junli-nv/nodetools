"""Run the documented analysis on synthetic logs, without device access."""
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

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
    assert "n[499-500]" in out and "Mode On (498) Off" in " ".join(out.split()) and "BootMode" not in out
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
    for row in rows[::2]:
        row["MetricProperty"] = row["MetricProperty"].replace("Ports/2", "Ports/3")
    r = read("gb200")
    assert r.returncode != 0 and "Ports/2 " in r.stderr and "Ports/3 " in r.stderr
    for row in rows:
        row["MetricProperty"] = row["MetricProperty"].replace("Ports/3", "Ports/2")
    rows.pop()
    assert read("gb200").returncode != 0


COMMON = ("nodebios", "nodeinventory")
HEALTH = COMMON + ("nodefan", "nodepsu")
COVERAGE = {
    "SMC": HEALTH,
    "Aivres / KAYTUS": HEALTH,
    "Dell": HEALTH + ("nodetemp",),
    "Lenovo": COMMON,
    "Compal": HEALTH,
    "Gigabyte": COMMON,
    "AMI": COMMON,
    "BYD": COMMON,
    "DGX": COMMON,
    "Netweb": COMMON + ("nodepsu",),
    "GB200 NVL": COMMON + ("nodeeventlog", "nodefan", "nvsweventlog", "nvswhc", "pspsu"),
}
SIMPLE = {"AMI", "BYD", "DGX", "Netweb"}


@pytest.mark.parametrize("vendor,command", [
    (vendor, command) for vendor, commands in COVERAGE.items() for command in commands
])
def test_vendor_analysis(tmp_path, vendor, command):
    code = recipe(command, vendor)
    assert not re.search(r"^\./(?!nodetools bak )", code, re.M)
    if command == "nodebios":
        name = "bios-raw.txt" if vendor == "Dell" else "bios.txt"
        sep = ": " if vendor.startswith("Aivres") else "="
        (tmp_path / name).write_text(f"n1: CPU_Mode{sep}Enabled\nn2: CPU_Mode{sep}Disabled\n")
        out = check(tmp_path, code)
        assert "n1" in out and "n2" in out
        if vendor in SIMPLE:
            assert "CPU_Mode" not in out
        else:
            assert "Enabled" in out and "Disabled" in out
        if vendor not in SIMPLE and vendor != "Lenovo":
            with (tmp_path / "bios.txt").open("a") as f:
                f.write(f"n1: Turbo{sep}On\n")
            out = check(tmp_path, recipe(command, vendor, 1))
            assert "<missing> (1): n2" in out and "Disabled" in out
    elif command == "nodeinventory":
        check_inventory(tmp_path, vendor, code)
    else:
        check_health(tmp_path, vendor, command, code)


def check_inventory(tmp, vendor, code):
    data = ("n1: ActiveBMC 1.0\nn2: ActiveBMC 2.0\nn1: BackupBMC 1.0\n"
            "n1: HGX_FW_GPU_0 3.1\nn1: Shared 7\nn2: Shared 7\n")
    if vendor in SIMPLE:
        data += "n1: Absent null\n"
    (tmp / "fw.txt").write_text(data)
    out = check(tmp, code)
    assert "n1" in out and "n2" in out
    if vendor in ("SMC", "Lenovo"):
        assert "HGX_FW_GPU_0 3.1" in out
        assert "NO_ROWS CPLD" in out if vendor == "SMC" else "NO_ROWS UEFI" in out
        label = "GPU" if vendor == "SMC" else "HGX_FW_GPU"
        assert f"n2\n---------------\nNO_ROWS {label}" in out
    else:
        assert "ActiveBMC 1.0" in out and "ActiveBMC 2.0" in out
    if vendor.startswith("Aivres"):
        assert "NO_ROWS BackupBMC" in out and "Shared" not in out
    if vendor in SIMPLE:
        assert out.count("Absent null") == 1


def check_health(tmp, vendor, command, code):
    if command == "nodefan":
        path = tmp / "fan.txt"
        path.write_text("n1: 1,F1,500,OK\nn2: 1,F1,0,Critical\nn3: 1,F1,55%,OK\n")
        out = check(tmp, code)
        assert "0,Critical" in out and "55%" not in out
        assert ("500,OK" in out) == (vendor == "Dell")
        if vendor == "Dell":
            path.write_text("n1: RedundancyType,N+1\nn1: Cooling1,OK\nn2: Cooling1,Critical\n")
            out = check(tmp, recipe(command, vendor, 1))
            assert "N+1" in out and "Cooling1,Critical" in out and "Cooling1,OK" not in out
    elif command in ("nodepsu", "pspsu"):
        (tmp / "psu.txt").write_text("n1: 5,Critical,out=0W\nn2: 5,OK,out=100W\nn3: 5,OK,out=99W\n")
        out = check(tmp, code)
        assert "Critical" in out and "100W" not in out
        assert ("99W" in out) == (vendor != "Netweb")
    else:
        name, bad, good = {
            "nodetemp": ("temp", "0,CPU,OK,NA", "0,CPU,OK,35"),
            "nodeeventlog": ("events", "property PCB_TEMP_ALERT-I detected", "Boot completed"),
            "nvsweventlog": ("switch", "Critical fan fault", "Normal"),
            "nvswhc": ("hc", "WARN,RIP:0,IB_TIMEOUT:3", "OK,RIP:0,IB_TIMEOUT:0"),
        }[command]
        (tmp / (name + ".txt")).write_text(f"n1: {bad}\nn2: {good}\n")
        out = check(tmp, code)
        assert "n1: " + bad in out and good not in out
