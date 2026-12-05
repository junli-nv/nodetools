import copy
from types import SimpleNamespace

import pytest

from nodetools_runtime import cli, completion, model, oem
from nodetools_runtime.errors import CapUnsupported, NodetoolsError, TransportError
from nodetools_runtime.inventory import Host
from nodetools_runtime.oem.hgx.smc import _BIOS_BASE
from nodetools_runtime.oem.hgx.smc_bios import OPT, SYSTEM, TARGET
from nodetools_runtime.subjects import bios

REGISTRY = "/redfish/v1/Registries/BiosAttributeRegistry"


class Redfish:
    def __init__(self, name="SYS-822GS-NBRT"):
        self.calls = []
        self.reject = None
        self.data = {
            SYSTEM: {"Manufacturer": "Supermicro", "Model": name},
            SYSTEM + "/Bios": {
                "AttributeRegistry": "BiosAttributeRegistry.v1_0_0",
                "Attributes": {**OPT, "LatencyOptimizedMode": "Disabled",
                               "ENERGY_PERF_BIAS_CFGMode": "Balanced Performance",
                               "ACPIC6xEnumeration": "Auto", "PackageCState": "Auto"},
            },
            TARGET: {"Attributes": {}},
            REGISTRY: {"RegistryEntries": {"Attributes": [
                {"AttributeName": k, "Type": "Enumeration", "ReadOnly": False,
                 "Value": [{"ValueName": v}]} for k, v in OPT.items()
            ]}},
        }

    def get(self, path):
        self.calls.append(("GET", path))
        return copy.deepcopy(self.data.get(path))

    def patch(self, path, body, **kwargs):
        self.calls.append(("PATCH", path, copy.deepcopy(body)))
        self.data[path]["Attributes"].update(body["Attributes"])
        if self.reject:
            self.data[path]["Attributes"][self.reject] = "Rejected"
        return 200, {}

    def post(self, *args, **kwargs):
        raise AssertionError("opt must never reboot or POST")

    def close(self):
        pass

    def set_deadline(self, deadline):
        pass


def device(rf):
    host = Host("HGX002", "192.0.2.2", {}, ["compute"])
    d = model.Device(host, redfish_factory=lambda _: rf)
    d.identity = {"manufacturer": "Supermicro", "model": rf.data[SYSTEM]["Model"]}
    d.odm = oem.for_device(d)
    return d


@pytest.mark.parametrize("name", ["SYS-822GS-NBRT", "SYS-822GS-NB3RT"])
def test_opt_preview_and_complete_staging(name):
    rf = Redfish(name)
    d = device(rf)
    lines = bios.collect(d, "opt", SimpleNamespace(bios_dry_run=True))
    assert "no settings written" in lines[-1]
    assert all(call[0] == "GET" for call in rf.calls)
    bios.collect(d, "opt", None)
    patches = [c for c in rf.calls if c[0] == "PATCH"]
    assert patches == [("PATCH", TARGET, {"Attributes": OPT})]
    assert rf.data[TARGET]["Attributes"] == OPT
    assert "ENERGY_PERF_BIAS_CFGMode" not in OPT
    assert not any("CState" in key or "C6" in key for key in OPT)
    assert OPT["PowerPerformanceTuning"] == "OS Controls EPB"
    rf.calls.clear()
    bios.collect(d, "opt", None)
    assert all(c[0] == "GET" for c in rf.calls)


@pytest.mark.parametrize("failure", ["missing", "enum", "readonly", "duplicate"])
def test_opt_rejects_incomplete_or_invalid_preset_before_patch(failure):
    rf = Redfish()
    rows = rf.data[REGISTRY]["RegistryEntries"]["Attributes"]
    if failure == "missing":
        del rf.data[SYSTEM + "/Bios"]["Attributes"]["SNC"]
    elif failure == "enum":
        rows[4]["Value"] = [{"ValueName": "Auto"}]
    elif failure == "readonly":
        rows[4]["ReadOnly"] = True
    else:
        rows.append(copy.deepcopy(rows[4]))
    with pytest.raises(CapUnsupported):
        bios.collect(device(rf), "opt", None)
    assert all(c[0] == "GET" for c in rf.calls)


def test_opt_checks_pending_readback():
    rf = Redfish()
    rf.reject = "LatencyOptimizedMode"
    with pytest.raises(TransportError, match="readback did not match: LatencyOptimizedMode"):
        bios.collect(device(rf), "opt", None)


def test_opt_already_active_and_base_unchanged():
    rf = Redfish()
    rf.data[SYSTEM + "/Bios"]["Attributes"].update(OPT)
    assert bios.collect(device(rf), "opt", None) == ["HGX002: BIOS opt already active."]
    assert all(c[0] == "GET" for c in rf.calls)
    assert _BIOS_BASE == {"Attributes": {
        "SNC": "Disabled", "IntelVirtualizationTechnology": "Disabled",
    }}


@pytest.mark.parametrize("kind", ["model", "vendor", "system", "oem", "updates"])
def test_opt_rejects_wrong_scope_without_writing(kind):
    rf = Redfish()
    d = device(rf)
    opts = None
    if kind == "model":
        rf.data[SYSTEM]["Model"] = "UNKNOWN"
    elif kind == "vendor":
        rf.data[SYSTEM]["Manufacturer"] = "Other"
    elif kind == "system":
        d.vars["system_id"] = "2"
    elif kind == "oem":
        from nodetools_runtime.oem.nvl.smc import SmcNvl
        d.odm = SmcNvl()
    else:
        opts = SimpleNamespace(bios_updates=["SNC=Enabled"])
    with pytest.raises((CapUnsupported, NodetoolsError)):
        bios.collect(d, "opt", opts)
    assert all(c[0] == "GET" for c in rf.calls)


def test_opt_reads_advertised_registry_document():
    rf = Redfish()
    document = REGISTRY + ".json"
    rf.data[document] = rf.data[REGISTRY]
    rf.data[REGISTRY] = {"Location": [{"Language": "en", "Uri": document}]}
    bios.collect(device(rf), "opt", SimpleNamespace(bios_dry_run=True))
    assert ("GET", document) in rf.calls


def test_opt_rejects_external_registry_uri():
    rf = Redfish()
    rf.data[REGISTRY] = {"Location": [{"Language": "en", "Uri": "https://invalid/registry"}]}
    with pytest.raises(CapUnsupported, match="local Redfish"):
        bios.collect(device(rf), "opt", None)
    assert all(c[0] == "GET" for c in rf.calls)


def test_opt_cli_help_and_completion():
    words = ["nodebios", "HGX002", "o"]
    assert "opt" in completion.candidates(words, 2)
    args = cli.parse_args(["nodebios", "HGX002", "opt", "--dry-run", "-x"])
    opts = cli.Options(args)
    assert opts.bios_dry_run and opts.debug
    with pytest.raises(NodetoolsError, match="--dry-run requires"):
        bios.collect(device(Redfish()), "base", opts)


@pytest.mark.parametrize("dry_run", [True, False])
def test_opt_actual_cli_single_and_mixed_batch(tmp_path, monkeypatch, capsys, dry_run):
    from nodetools_runtime import runtime
    inv = tmp_path / "inventory.ini"
    inv.write_text("[compute]\nHGX002 host=192.0.2.2\nHGX003 host=192.0.2.3\n"
                   "[compute:vars]\nplatform=hgx\noem=smc\ngeneration=b200\n")
    transports = {}

    def build(host, options, **kwargs):
        rf = Redfish()
        if host.name == "HGX003":
            rf.data[SYSTEM]["Model"] = "UNSUPPORTED-SMC-MODEL"
        d = model.Device(host, redfish_factory=lambda _: rf)
        d.identity = {"manufacturer": "Supermicro", "model": rf.data[SYSTEM]["Model"]}
        transports[host.name] = rf
        return d

    monkeypatch.setattr(runtime, "build_device", build)
    flags = ["--dry-run"] if dry_run else []
    assert cli.main(["nodebios", "HGX002", "opt", "-i", str(inv), *flags]) == 0
    assert "HGX002:" in capsys.readouterr().out
    assert any(c[0] == "PATCH" for c in transports["HGX002"].calls) is (not dry_run)
    assert cli.main(["nodebios", "HGX[002-003]", "opt", "-i", str(inv), *flags]) == 1
    output = capsys.readouterr().out
    assert "HGX002:" in output and "HGX003:" in output
    assert all(c[0] == "GET" for c in transports["HGX003"].calls)


def test_opt_help_examples_cover_preview_and_write():
    from nodetools_runtime.arguments import build_parser
    parser = build_parser()
    help_text = next(a.choices for a in parser._actions
                     if getattr(a, "choices", None) and "nodebios" in a.choices)["nodebios"].format_help()
    assert "nodebios HGX002 opt --dry-run" in help_text
    assert "nodebios HGX002 opt" in help_text
    assert "OS controls EPB" in help_text


def test_opt_dry_run_without_opt_is_rejected_before_inventory(capsys):
    assert cli.main(["nodebios", "HGX002", "--dry-run", "-i", "/does/not/exist"]) == 1
    assert "--dry-run requires nodebios NODE opt" in capsys.readouterr().err

def test_opt_real_b200_readonly_sample():
    import hashlib
    import json
    from pathlib import Path

    folder = Path(__file__).resolve().parents[1] / "docs/bios-profiles/smc"
    path = folder / "sys-822gs-nbrt-opt-read.json"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert f"{digest}  {path.name}" in (folder / "SHA256SUMS").read_text().splitlines()
    sample = json.loads(path.read_text())
    assert sample["model"] == "SYS-822GS-NBRT"
    assert sample["captured_at"] and sample["revision"]
    rf = Redfish()
    rf.data = sample["resources"]
    rows = bios.collect(device(rf), "opt", SimpleNamespace(bios_dry_run=True))
    assert len(rows) == len(OPT) + 1
    assert "no settings written" in rows[-1]
    assert rf.calls == [
        ("GET", SYSTEM),
        ("GET", SYSTEM + "/Bios"),
        ("GET", REGISTRY),
        ("GET", "/registries/BiosAttributeRegistry.1.0.0.json"),
        ("GET", TARGET),
    ]
    for name, value in OPT.items():
        assert any(f"{name}:" in row and f"target={value}" in row for row in rows)


def test_opt_display_label_is_not_used_when_active_uses_registry_id():
    rf = Redfish()
    entry = rf.data[REGISTRY]["RegistryEntries"]["Attributes"][0]
    entry["Value"] = [{"ValueName": "0", "ValueDisplayName": OPT["WorkloadProfile"]}]
    rf.data[SYSTEM + "/Bios"]["Attributes"]["WorkloadProfile"] = "0"
    with pytest.raises(CapUnsupported, match="WorkloadProfile"):
        bios.collect(device(rf), "opt", None)
    assert all(call[0] == "GET" for call in rf.calls)

def test_opt_hgx125_real_staging_sample():
    import hashlib
    import json
    from pathlib import Path

    folder = Path(__file__).resolve().parents[1] / "docs/bios-profiles/smc"
    path = folder / "sys-822gs-nbrt-hgx125-opt-validation.json"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert f"{digest}  {path.name}" in (folder / "SHA256SUMS").read_text().splitlines()
    sample = json.loads(path.read_text())
    assert sample["patch_count"] == 1
    assert sample["patches"][0]["body"] == {"Attributes": OPT}
    before = sample["states"]["before"]["resources"]
    after = sample["states"]["after_stage"]["resources"]
    assert before[SYSTEM + "/Bios"]["Attributes"]["SNC"] == "Auto"
    assert before[SYSTEM + "/Bios"]["Attributes"]["IntelVirtualizationTechnology"] == "Enabled"
    assert after[TARGET]["Attributes"] == OPT
    assert sample["states"]["after_activation"]["resources"][SYSTEM + "/Bios"]["Attributes"] == OPT
    assert before[SYSTEM + "/Bios"]["Attributes"] == after[SYSTEM + "/Bios"]["Attributes"]
    rf = Redfish()
    rf.data = copy.deepcopy(before)
    bios.collect(device(rf), "opt", None)
    assert [c for c in rf.calls if c[0] == "PATCH"] == [
        ("PATCH", TARGET, {"Attributes": OPT}),
    ]
    assert rf.data[TARGET]["Attributes"] == OPT
    rf.data.update(copy.deepcopy(sample["states"]["after_activation"]["resources"]))
    rf.calls.clear()
    assert bios.collect(device(rf), "opt", None) == ["HGX002: BIOS opt already active."]
    assert all(call[0] == "GET" for call in rf.calls)
    assert sample["os"]["before_numa_nodes"] == 4
    assert sample["os"]["after_numa_nodes"] == 2
    assert sample["os"]["same_gpu_uuids"]
    assert sample["verification"]["unexpected_active_changes"] == []
