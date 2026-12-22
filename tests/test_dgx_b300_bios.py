import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.oem.vendors.nvidia.hgx import dgx_b300 as dgx
from nodetools_runtime.subjects import bios


@pytest.fixture
def preview(monkeypatch):
    path = Path(__file__).resolve().parents[1] / "docs/hardware/nvidia/hgx/dgx-b300/bios-preview.json"
    data = json.loads(path.read_text())
    data[dgx._SETTINGS] = {"AttributeRegistry": dgx._REGISTRY, "Attributes": {}}
    calls = []

    def get(device, path, required):
        assert required
        calls.append(path)
        return data[path]

    monkeypatch.setattr(dgx.common, "resource", get)
    dev = SimpleNamespace(name="sample", vars={}, odm=dgx.DgxB300())

    def run(action, dry=True):
        return bios.collect(dev, action, SimpleNamespace(bios_dry_run=dry))

    return run, data, calls


@pytest.mark.parametrize("action,count", [("base", 3), ("opt", 20)])
def test_preview(preview, action, count):
    run, data, calls = preview
    rows = run(action)
    assert calls == [dgx._SYSTEM, dgx._BIOS, dgx._SETTINGS, dgx._REG_PATH]
    assert len(rows) == count + 1
    assert "DIFF ProcessorVmxEnable active=Enable pending=<none> target=Disable" in rows[0]
    assert all(" OK " in row for row in rows[1:-1])
    assert "SNC N/A" in rows[-1]
    assert "BLOCKED DGX B300 presets are preview-only" in rows[-1]
    data[dgx._BIOS]["Attributes"]["ProcessorVmxEnable"] = "Disable"
    assert all(" OK " in row for row in run(action)[:-1])
    calls.clear()
    with pytest.raises(CapUnsupported, match="SNC"):
        run(action, False)
    assert not calls


def test_optional_and_pending(preview):
    run, data, _ = preview
    data[dgx._SETTINGS]["Attributes"]["TurboMode"] = "Disable"
    del data[dgx._BIOS]["Attributes"]["PctEnable"]
    rows = run("opt")
    assert any("DIFF TurboMode" in row for row in rows)
    assert any("SKIP PctEnable" in row for row in rows)
    assert not any("TurboMode" in row for row in run("base"))


@pytest.mark.parametrize("case", ["model", "cpu", "link", "readonly", "dependency", "registry"])
def test_reject_invalid_profile(preview, case):
    run, data, _ = preview
    if case == "model":
        data[dgx._SYSTEM]["Model"] = "DGXB200"
    elif case == "cpu":
        data[dgx._SYSTEM]["ProcessorSummary"] = {}
    elif case == "link":
        data[dgx._BIOS]["@Redfish.Settings"] = {}
    elif case == "readonly":
        entries = data[dgx._REG_PATH]["RegistryEntries"]["Attributes"]
        next(a for a in entries if a["AttributeName"] == "ProcessorVmxEnable")["ReadOnly"] = True
    elif case == "dependency":
        data[dgx._SETTINGS]["Attributes"]["ProcessorLtsxEnable"] = "Enable"
    else:
        data[dgx._REG_PATH]["Id"] = "unknown"
    with pytest.raises(CapUnsupported):
        run("opt")
