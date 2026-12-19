"""Replay field reads declared by the hardware model manifests."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from nodetools_runtime.commands import context
from nodetools_runtime.commands import operations
from nodetools_runtime import cli, oem
from nodetools_runtime.audit import read_audit, redfish_snapshot
from nodetools_runtime.core import runtime
from nodetools_runtime.caps import tray_monitor
from nodetools_runtime.core.inventory import Host

ROOT = Path(__file__).resolve().parents[1] / "docs/hardware"


def samples():
    for manifest in sorted(ROOT.rglob("redfish-archives/manifests/*/*.json")):
        detail = json.loads(manifest.read_text())
        for sample in detail["samples"]:
            yield manifest.parents[2] / sample["file"], sample, detail["model"]


ARCHIVES = list(samples())
SAMPLES = [(p, s["read_audit"]) for p, s, _ in ARCHIVES if "read_audit" in s]


def test_audit_layout():
    assert SAMPLES and not (ROOT / "read-audits.json").exists()
    assert not list(ROOT.rglob("read-audit-[0-9]*"))
    for path, audit in SAMPLES:
        assert audit["cases"] and path.is_file()
        if "nvos" in audit:
            nv = json.loads((path.parent.parent / audit["nvos"]).read_text())
            assert nv.keys() <= audit["cases"].keys()
        for relative in audit.get("exceptions", {}).values():
            redfish_snapshot.load(path.parent.parent / relative)


def load_sample(path):
    data = redfish_snapshot.load(path)
    if "supplement" in data:
        # Older resources must not mask missing responses from the current run.
        paths = data["supplement"]["captured_at"]
        data["resources"] = {key: data["resources"][key] for key in paths}
    current = data.get("scope", {}).get("current_paths")
    if current:
        data["resources"] = {key: data["resources"][key] for key in current}
    return data


@pytest.fixture
def offline(monkeypatch):
    def block(*args, **kwargs):
        pytest.fail("Unexpected network or subprocess access during replay")

    monkeypatch.setattr("socket.socket.connect", block)
    monkeypatch.setattr("subprocess.Popen", block)
    monkeypatch.setattr(runtime.nvos, "_ssh", block)


@pytest.mark.parametrize("path,audit,label", [
    pytest.param(path, audit, label, id=f"{path.name}-{label}")
    for path, audit in SAMPLES for label in audit["cases"]
])
def test_field_read(path, audit, label, offline, monkeypatch):
    data = load_sample(path)
    spec = audit["cases"][label]
    role = data["device"]["role"]
    variables = {**data["device"], **spec.get("variables", {})}
    host = Host("snapshot", address="snapshot", variables=variables, groups=[role])
    transport = redfish_snapshot.Replay(data)
    install_transport(monkeypatch, transport)
    check_field_case(path, audit, label, host, role, spec, transport, monkeypatch)


def install_transport(monkeypatch, transport):
    build = runtime.build_device

    def device(host, options, *args, **kwargs):
        return build(host, options, apply_deadline=False, load_profile=False,
                     redfish_factory=lambda *a, **kw: transport, ipmi_factory=lambda *a, **kw: None)

    monkeypatch.setattr(runtime, "build_device", device)


def check_field_case(path, audit, label, host, role, spec, transport, monkeypatch):
    nv = json.loads((path.parent.parent / audit["nvos"]).read_text()) if "nvos" in audit else {}
    queries = []

    def ssh(host, options, command, deadline):
        record = nv[label]
        marker = "lm5066i-vin-iin-pin" if command == runtime.nvos._HSC else command
        assert record["path"] == "nvos:" + marker
        queries.append(marker)
        return SimpleNamespace(stdout=record["stdout"], stderr="", returncode=record["status"])

    if label in nv:
        monkeypatch.setattr(runtime.nvos, "_ssh", ssh)
    cases = {case["id"]: case for case in read_audit.cases_for(role)}
    result = read_audit.run_case(host, cases[spec["case"]])
    assert not result["error"], result["error"]
    assert result["rows"] == spec["rows"]
    assert not transport.missing and not transport.failed
    assert bool(queries) == (label in nv)


@pytest.mark.parametrize("path,audit", [
    pytest.param(path, audit, id=path.name) for path, audit in SAMPLES if "monitor_requests" in audit
])
def test_monitor_summary(path, audit, offline):
    data = load_sample(path)
    host = Host("snapshot", address="snapshot", variables=data["device"], groups=["compute"])
    transport = redfish_snapshot.Replay(data)
    options = context.Options(read_audit.parse_args(["nodemon", "snapshot"]))
    device = runtime.build_device(
        host, options, apply_deadline=False, load_profile=False,
        redfish_factory=lambda *a, **kw: transport, ipmi_factory=lambda *a, **kw: None,
    )
    try:
        device.odm = oem.for_device(device, "monitor", configured_read=True)
        rows = tray_monitor.collect_summary(device)
        assert {r["kind"] for r in rows if r.get("value") is not None} == {f[0] for f in tray_monitor.FIELDS}
        assert not transport.missing and not transport.failed
        assert len(transport.requests) == audit["monitor_requests"]
    finally:
        device.close()


def public_cases(role):
    for case in read_audit.cases_for(role):
        if case["cap"] in ("eventlog", "tasks") or case["id"].endswith("/tasks"):
            continue
        if case["kind"] == "management" and role != "compute":
            continue
        yield case


def combinations():
    for path, sample, model in ARCHIVES:
        role = redfish_snapshot.load(path)["device"]["role"]
        for case in public_cases(role):
            yield pytest.param(path, sample, model, case, id=f"{path.name}-{case['id']}")


@pytest.mark.parametrize("path,sample,model,case", list(combinations()))
def test_public_read(path, sample, model, case, offline, monkeypatch):
    """Exercise all applicable cases, including those with incomplete evidence."""
    snap = load_sample(path)
    variables = dict(snap["device"])
    role = variables["role"]
    variables.setdefault("system_model", model)
    if role == "nvswitch":
        variables.update(nvswitch_sensor_backend="bmc", nvswitch_psu_backend="bmc")
    host = Host("snapshot", address="snapshot", variables=variables, groups=[role])
    transport = redfish_snapshot.Replay(snap)
    install_transport(monkeypatch, transport)
    result = read_audit.run_case(host, case)
    expected = sample["offline_reads"]
    gap = expected["gaps"].get(case["id"])
    if gap == "missing":
        assert transport.missing
    elif gap == "failed_capture":
        assert transport.failed and not transport.missing
    elif gap == "empty_psu":
        assert "no local PSU resources" in result["error"]
    elif gap == "ipmi":
        assert "ipmitool unavailable" in result["error"]
    else:
        assert gap is None
        assert not transport.missing and not transport.failed and transport.requests
        assert not result["error"], result["error"]
        assert result["rows"] == expected["rows"][case["id"]]


def exception_samples():
    for path, audit in SAMPLES:
        for label, relative in audit.get("exceptions", {}).items():
            yield pytest.param(label, path.parent.parent / relative, id=label)


@pytest.mark.parametrize("label,path", list(exception_samples()))
def test_exception_sample(label, path):
    resources = redfish_snapshot.load(path)["resources"]
    if label in ("shelf-a", "shelf-b"):
        base = "/redfish/v1/Chassis/PowerShelf_0/PowerSubsystem/PowerSupplies/5"
        status = resources[base]["body"]["Status"]
        metrics = resources[base + "/Metrics"]["body"]
        assert status["Health"] == "Critical" and status["State"] == "Disabled"
        assert metrics["OutputPowerWatts"]["Reading"] == 0
        assert metrics["InputVoltage"]["Reading"] > 0
    elif label in ("ssd-absent", "individual-temp"):
        sensors = [r["body"] for p, r in resources.items() if "/Sensors/" in p]
        assert len(sensors) == (4 if label == "ssd-absent" else 27)
        assert sum(s["Status"]["State"] == "Absent" and s["Reading"] is None for s in sensors) == 4
        assert sum(isinstance(s["Reading"], (float, int)) for s in sensors) == len(sensors) - 4
    elif label == "switch-temp":
        assert resources["/redfish/v1/Chassis/MGX_BMC_0/Sensors?$expand=."]["status"] == 404
        assert sum(r["status"] == 200 for r in resources.values()) == 2
    else:
        pytest.fail(f"Missing exception check for {label}")


def test_gb300_field_resources():
    for path, audit in SAMPLES:
        snap = load_sample(path)
        if snap["device"].get("generation") != "gb300":
            continue
        resources = snap["resources"]
        if snap["device"].get("oem") == "delta":
            assert len(resources["/redfish/v1/UpdateService/FirmwareInventory?$expand=."]["body"]["Members"]) == 4
        if snap["device"].get("oem") == "wistron":
            assert resources["/redfish/v1/Systems/system"]["body"]["PowerState"] == "On"


@pytest.fixture(autouse=True)
def verify_rendered_sensors(monkeypatch):
    """Exercise the display layer on actual sensor rows, including NVOS responses."""
    import csv
    import re
    from nodetools_runtime.core import report

    invoke = read_audit._invoke

    def checked(host, case, options):
        result = invoke(host, case, options)
        cap = case["cap"]
        if cap not in ("fan", "temp", "inlet", "psu") or result.get("error"):
            return result
        before = operations._json_readings(result)
        for details in (False, True):
            lines = report.render([result], details=details)
            assert len(lines) == len(result["readings"])
            for line, row in zip(lines, result["readings"]):
                cells = next(csv.reader([line.split(": ", 1)[1]]))
                if cap == "psu" and details:
                    watts = cells[-2:]
                    if row["id"] == "HSC-DC-IN":
                        assert len(cells) == 4
                        assert all(re.fullmatch(r"NA|-?\d+\.\d", v) for v in cells[1:3])
                        watts = cells[-1:]
                    assert all(re.fullmatch(r"NA|-?\d+", v) for v in watts)
                elif cap == "psu":
                    if cells[-1].startswith(("in=", "out=")):
                        for part in cells[-1].split("/"):
                            assert re.fullmatch(r"(in|out)=-?\d+(W|\.\d[AV])", part)
                else:
                    field = cells[2] if cap == "fan" else cells[-1]
                    assert re.fullmatch(r"NA|-?\d+%?", field)
        assert operations._json_readings(result) == before
        return result

    monkeypatch.setattr(read_audit, "_invoke", checked)


def test_wistron_absent_ssd_temperature(offline):
    from nodetools_runtime.caps import fixed
    from nodetools_runtime.oem.vendors.wistron.nvl.sensors import WISTRON_GB300_TEMP

    folder = ROOT / "wistron/nvl/gb300/compute_tray/read-exceptions"
    data = redfish_snapshot.load(folder / "ssd-absent.redfish.json.gz")
    extra = redfish_snapshot.load(folder / "individual-temp.redfish.json.gz")
    for uri, response in extra["resources"].items():
        if "_SSD_" in uri:
            data["resources"].setdefault(uri, response)
    device = SimpleNamespace(vars={}, odm=SimpleNamespace(direct_read_sets=WISTRON_GB300_TEMP),
                             redfish=redfish_snapshot.Replay(data))
    rows = fixed.collect(device, "temp")
    assert len(rows) == 57 and not fixed.completeness_error(device, "temp", rows)
    absent = [r for r in rows if r.get("state") == "Absent"]
    assert len(absent) == 6 and all(not r["available"] for r in absent)
    assert len(device.redfish.requests) == 16
    data["resources"][absent[0]["source"]]["body"]["Status"]["State"] = "Enabled"
    device.redfish = redfish_snapshot.Replay(data)
    assert not fixed.collect(device, "temp")
    absent[0].pop("state")
    assert fixed.completeness_error(device, "temp", rows)
