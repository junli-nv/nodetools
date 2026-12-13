"""Synthetic registry fixtures are not hardware certification."""
import copy
from pathlib import Path
from types import SimpleNamespace

import pytest

from nodetools_runtime import cli, model, oem
from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.inventory import Host
from nodetools_runtime.oem.vendors.aivres.hgx.bios import leaves
from nodetools_runtime.subjects import bios

SYSTEM = "/redfish/v1/Systems/1"
PARENT = SYSTEM + "/Bios"
TARGET = PARENT + "/Settings"
REGISTRY = "/redfish/v1/Registries/TestBios"


class Redfish:
    def __init__(self, cpu="intel", maker="KAYTUS", product="NEW-MODEL"):
        self.calls = []
        self.reject = False
        attributes = ({
            "SocketMpLinkConfig": {"SNC": "Enabled"},
            "SocketProcessorCoreConfig": {"VMX": "Enabled", "Hardware Prefetcher": "Enabled"},
        } if cpu == "intel" else {
            "AmdCbs": {"NUMA nodes per socket": "NPS4", "SVM Mode": "Enabled",
                       "L3 Cache as NUMA Domain": "Enabled"},
        })
        self.expected = copy.deepcopy(attributes)
        for group in self.expected.values():
            for key in group:
                group[key] = "NPS1" if key == "NUMA nodes per socket" else "Disabled"
        rows = []
        for path, current in leaves(attributes).items():
            values = ["NPS1", "NPS4"] if current == "NPS4" else ["Enabled", "Disabled"]
            rows.append({"AttributeName": ".".join(path), "Type": "Enumeration",
                         "ReadOnly": False, "Value": [{"ValueName": v} for v in values]})
        self.data = {
            SYSTEM: {"Manufacturer": maker, "Model": product,
                     "ProcessorSummary": {"Model": "Intel Xeon 6767P" if cpu == "intel" else "AMD EPYC 9375F"},
                     "Bios": {"@odata.id": PARENT}},
            PARENT: {"Attributes": attributes, "AttributeRegistry": "TestBios.v1_0_0",
                     "@Redfish.Settings": {"SettingsObject": {"@odata.id": TARGET}}},
            TARGET: {"Attributes": {"Unrelated": {"Keep": "Original"}}},
            REGISTRY: {"RegistryEntries": {"Attributes": rows}},
        }

    def get(self, path):
        self.calls.append(("GET", path))
        return copy.deepcopy(self.data.get(path))

    def patch(self, path, body, etag_source=None):
        self.calls.append(("PATCH", path, copy.deepcopy(body), etag_source))
        for group, values in body["Attributes"].items():
            self.data[path]["Attributes"].setdefault(group, {}).update(values)
        if self.reject:
            self.data[path]["Attributes"].pop(next(iter(body["Attributes"])))
        return 200, {}

    def post(self, *args, **kwargs):
        raise AssertionError("opt must not reboot")

    def close(self):
        pass

    def set_deadline(self, deadline):
        pass


def device(rf, host=None):
    host = host or Host("HGX390", "192.0.2.1",
                {"platform": "hgx", "oem": "aivres", "generation": "b300"}, ["compute"])
    d = model.Device(host, redfish_factory=lambda _: rf)
    identity = rf.data[SYSTEM]
    d.identity = {"manufacturer": identity["Manufacturer"], "model": identity["Model"]}
    d.odm = oem.for_device(d)
    return d


@pytest.mark.parametrize("cpu", ["intel", "amd"])
@pytest.mark.parametrize("maker,product", [
    ("KAYTUS", "KR9288-X3-A0-F0-01"), ("AIVRES", "NEW-MODEL")])
def test_opt_preview_staging_readback_and_idempotence(cpu, maker, product):
    rf = Redfish(cpu, maker, product)
    d = device(rf)
    assert "no settings written" in bios.collect(d, "opt", SimpleNamespace(bios_dry_run=True))[-1]
    assert all(c[0] == "GET" for c in rf.calls)
    bios.collect(d, "opt", None)
    assert [c for c in rf.calls if c[0] == "PATCH"] == [
        ("PATCH", TARGET, {"Attributes": rf.expected}, PARENT)]
    assert rf.data[TARGET]["Attributes"]["Unrelated"] == {"Keep": "Original"}
    rf.calls.clear()
    bios.collect(d, "opt", None)
    assert all(c[0] == "GET" for c in rf.calls)
    rf.data[PARENT]["Attributes"] = copy.deepcopy(rf.expected)
    rf.data[TARGET]["Attributes"] = {}
    assert "already active" in bios.collect(d, "opt", None)[0]


@pytest.mark.parametrize("cpu", ["intel", "amd"])
@pytest.mark.parametrize("index", [0, 1, 2])
@pytest.mark.parametrize("failure", ["missing", "readonly", "enum", "duplicate"])
def test_invalid_profile_is_rejected_before_any_patch(cpu, index, failure):
    rf = Redfish(cpu)
    rows = rf.data[REGISTRY]["RegistryEntries"]["Attributes"]
    row = rows[index]
    if failure == "missing":
        group, key = row["AttributeName"].split(".")
        del rf.data[PARENT]["Attributes"][group][key]
    elif failure == "readonly":
        row["ReadOnly"] = True
    elif failure == "enum":
        row["Value"] = [{"ValueName": "Enabled"}]
    else:
        rows.append(copy.deepcopy(row))
    with pytest.raises(CapUnsupported):
        bios.collect(device(rf), "opt", None)
    assert all(c[0] == "GET" for c in rf.calls)


def test_nps1_uses_display_semantics_instead_of_numeric_registry_id():
    rf = Redfish("amd")
    row = rf.data[REGISTRY]["RegistryEntries"]["Attributes"][0]
    row["Value"] = [{"ValueName": "0", "ValueDisplayName": "NPS1"},
                    {"ValueName": "1", "ValueDisplayName": "NPS4"}]
    rf.data[PARENT]["Attributes"]["AmdCbs"]["NUMA nodes per socket"] = "1"
    bios.collect(device(rf), "opt", None)
    assert rf.data[TARGET]["Attributes"]["AmdCbs"]["NUMA nodes per socket"] == "0"


def test_pending_readback_must_match_every_target():
    rf = Redfish()
    rf.reject = True
    with pytest.raises(TransportError, match="readback did not match"):
        bios.collect(device(rf), "opt", None)


@pytest.mark.parametrize("failure", ["registry", "maker", "cpu", "link"])
def test_wrong_scope_and_missing_metadata_never_write(failure):
    rf = Redfish()
    if failure == "registry":
        del rf.data[PARENT]["AttributeRegistry"]
    elif failure == "maker":
        rf.data[SYSTEM]["Manufacturer"] = "Other"
    elif failure == "cpu":
        rf.data[SYSTEM]["ProcessorSummary"]["Model"] = "Unknown"
    else:
        rf.data[PARENT]["@Redfish.Settings"]["SettingsObject"]["@odata.id"] = SYSTEM + "/Other"
    with pytest.raises(CapUnsupported):
        bios.collect(device(rf), "opt", None)
    assert all(c[0] == "GET" for c in rf.calls)


def test_real_kaytus_archive_rejects_missing_registry_without_fabricating_metadata():
    from nodetools_runtime import redfish_snapshot
    root = Path(__file__).resolve().parents[1]
    archive = next((root / "docs/hardware/aivres/hgx/kr9288-x3/redfish-archives").glob("aivres*.gz"))
    snapshot = redfish_snapshot.load(archive)
    rf = Redfish()
    rf.data = {path: row["body"] for path, row in snapshot["resources"].items()
               if isinstance(row, dict) and row.get("status") == 200 and "body" in row}
    with pytest.raises(CapUnsupported, match="AttributeRegistry"):
        bios.collect(device(rf), "opt", SimpleNamespace(bios_dry_run=True))
    assert all(c[0] == "GET" for c in rf.calls)
    assert ("GET", SYSTEM + "/Processors/CPU0") in rf.calls
    assert ("GET", SYSTEM + "/Processors/CPU1") in rf.calls


@pytest.mark.parametrize("cpu", ["intel", "amd"])
def test_selected_system_paths_and_manual_set(cpu):
    rf = Redfish(cpu)
    d = device(rf)
    selected = "/redfish/v1/Systems/Node_2"
    for source in (TARGET, PARENT, SYSTEM):
        rf.data[source.replace(SYSTEM, selected)] = rf.data.pop(source)
    parent = selected + "/Bios"
    target = parent + "/Settings"
    rf.data[selected]["Bios"]["@odata.id"] = parent
    rf.data[parent]["@Redfish.Settings"]["SettingsObject"]["@odata.id"] = target
    d.vars["system_id"] = "Node_2"
    bios.collect(d, "opt", None)
    assert [c for c in rf.calls if c[0] == "PATCH"] == [
        ("PATCH", target, {"Attributes": rf.expected}, parent)]
    assert not any(c[1].startswith(SYSTEM + "/") for c in rf.calls)
    rf = Redfish(cpu)
    d = device(rf)
    key = "SocketProcessorCoreConfig.VMX" if cpu == "intel" else "AmdCbs.SVM Mode"
    bios.collect(d, "status", SimpleNamespace(bios_updates=[key + "=Disabled"]))
    assert len([c for c in rf.calls if c[0] == "PATCH"]) == 1
    assert "Unrelated" in rf.data[TARGET]["Attributes"]


@pytest.mark.parametrize("dry_run", [True, False])
def test_actual_cli_mixed_profile_batch(tmp_path, monkeypatch, capsys, dry_run):
    from nodetools_runtime import runtime
    inv = tmp_path / "inventory.ini"
    inv.write_text("[compute]\nHGX390 host=192.0.2.1\nHGX391 host=192.0.2.2\nHGX392 host=192.0.2.3\n[compute:vars]\n"
                   "platform=hgx\noem=aivres\ngeneration=b300\n")
    transports = {}

    def build(host, options, **kwargs):
        rf = Redfish("intel" if host.name == "HGX390" else "amd")
        d = device(rf, host)
        if host.name == "HGX392":
            del rf.data[PARENT]["AttributeRegistry"]
        transports[host.name] = rf
        return d

    monkeypatch.setattr(runtime, "build_device", build)
    flags = ["--dry-run"] if dry_run else []
    assert cli.main(["nodebios", "HGX[390-392]", "opt", "-i", str(inv), *flags]) == 1
    captured = capsys.readouterr()
    output = captured.out
    assert all(name + ":" in output for name in ("HGX390", "HGX391", "HGX392")), (output, captured.err)
    for name in ("HGX390", "HGX391"):
        assert any(c[0] == "PATCH" for c in transports[name].calls) is (not dry_run)
    assert all(c[0] == "GET" for c in transports["HGX392"].calls)


@pytest.mark.parametrize("uri", [
    "/registries/test.json", "/redfish/v1/Registries/test.json",
    "https://other/test.json", "/registries/../test.json"])
def test_registry_document_links_are_scoped(uri):
    rf = Redfish()
    data = rf.data[REGISTRY]
    rf.data[REGISTRY] = {"Location": [{"Language": "en", "Uri": uri}]}
    rf.data[uri] = data
    if uri.startswith("https:") or ".." in uri:
        with pytest.raises(CapUnsupported):
            bios.collect(device(rf), "opt", None)
        assert ("GET", uri) not in rf.calls
    else:
        bios.collect(device(rf), "opt", SimpleNamespace(bios_dry_run=True))
        assert ("GET", uri) in rf.calls
    assert all(c[0] == "GET" for c in rf.calls)


@pytest.mark.parametrize("key", ["Node Interleaving", "Socket Interleaving", "Virtual Numa"])
def test_exposed_topology_overrides_are_disabled(key):
    rf = Redfish()
    rf.data[PARENT]["Attributes"]["Topology"] = {key: "Enabled"}
    rf.data[REGISTRY]["RegistryEntries"]["Attributes"].append({
        "AttributeName": "Topology." + key, "Type": "Enumeration", "ReadOnly": False,
        "Value": [{"ValueName": "Enabled"}, {"ValueName": "Disabled"}]})
    bios.collect(device(rf), "opt", None)
    assert rf.data[TARGET]["Attributes"]["Topology"][key] == "Disabled"
