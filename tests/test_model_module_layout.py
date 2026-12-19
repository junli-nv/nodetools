"""Registered product modules must not regress to mixed shared/model layouts."""

import json
from collections import defaultdict
from pathlib import Path

import pytest

from nodetools_runtime.core import model
from nodetools_runtime import oem
from nodetools_runtime.core.inventory import Host

ROOT = Path(__file__).resolve().parents[1]
REGISTRIES = ("_GENERIC_READ_MODELS", "_HGX_READ_MODELS")

# Frozen pre-migration exceptions. Registry-baseline updates cannot add exceptions.
LEGACY_SHARED_REGISTRATIONS = frozenset({
    ("_GENERIC_READ_MODELS", ("hpe", "PROLIANT DL325 GEN10 PLUS"),
     "nodetools_runtime.oem.vendors.hpe.generic.models.HpeDl325"),
    ("_GENERIC_READ_MODELS", ("hpe", "PROLIANT DL380 GEN11"),
     "nodetools_runtime.oem.vendors.hpe.generic.models.HpeDl380Gen11"),
    ("_HGX_READ_MODELS", ("kaytus", "KR9288-X3-A0-F0-01"),
     "nodetools_runtime.oem.vendors.kaytus.hgx.KaytusKr9288"),
    ("_HGX_READ_MODELS", ("aivres", "KR9288-X3-A0-F0-01"),
     "nodetools_runtime.oem.vendors.kaytus.hgx.KaytusKr9288"),
})


def model_records():
    return [
        (name, tuple(key), type(adapter).__module__ + "." + type(adapter).__name__)
        for name in REGISTRIES
        for key, adapter in getattr(oem, name).items()
        if adapter is not None
    ]


def legacy_records(baseline=None):
    if baseline is None:
        baseline = json.loads((ROOT / "tests/fixtures/vendor_registry_baseline.json").read_text())
    return {(r["registry"], tuple(r["key"]), r["adapter"])
            for r in baseline if r["registry"] in REGISTRIES} & LEGACY_SHARED_REGISTRATIONS


def layout_issues(records, legacy):
    """Permit untouched historical layouts, never new or partially split layouts."""
    groups = defaultdict(list)
    for record in records:
        module, name = record[2].rsplit(".", 1)
        parts = module.split(".")
        assert parts[:3] == ["nodetools_runtime", "oem", "vendors"]
        assert parts[4] in ("generic", "hgx")
        owner = ".".join(parts[:5])
        relative = module[len(owner):].lstrip(".")
        common = relative in ("", "models", "common", "base")
        groups[owner].append((record, module, name, common))
    issues = []
    for owner, entries in groups.items():
        split = any(not common for _, _, _, common in entries)
        files = defaultdict(set)
        for record, module, name, common in entries:
            if common and (split or record not in legacy):
                issues.append("{}: move {} to its model module; synchronize sibling "
                              "models, registrations and evidence paths".format(owner, record[2]))
            if not common:
                files[module].add(name)
        for module, names in files.items():
            if len(names) > 1:
                issues.append("{}: distinct registered model classes share one module: {}".format(
                    module, ", ".join(sorted(names))))
    return issues


def test_registered_product_modules_are_consistent():
    assert layout_issues(model_records(), legacy_records()) == []


@pytest.mark.parametrize("platform", ["generic", "hgx"])
@pytest.mark.parametrize("shared", ["", ".models", ".common", ".base"])
def test_partial_split_is_rejected_for_any_vendor(platform, shared):
    owner = "nodetools_runtime.oem.vendors.example." + platform
    old = ("models", ("example", "OLD"), owner + shared + ".Old")
    new = ("models", ("example", "NEW"), owner + ".new.New")
    assert layout_issues([old, new], {old})


def test_new_model_cannot_expand_an_untouched_legacy_layout():
    prefix = "nodetools_runtime.oem.vendors.example.hgx.models."
    old = ("models", ("example", "OLD"), prefix + "Old")
    new = ("models", ("example", "NEW"), prefix + "New")
    assert layout_issues([old], {old}) == []
    assert layout_issues([old, new], {old})


def test_separate_modules_and_confirmed_aliases_are_allowed():
    owner = "nodetools_runtime.oem.vendors.example.hgx."
    records = [
        ("models", ("example", "ONE"), owner + "one.One"),
        ("models", ("example", "TWO"), owner + "two.Two"),
        ("models", ("alias", "ONE"), owner + "one.One"),
    ]
    assert layout_issues(records, set()) == []


def test_two_distinct_model_classes_cannot_share_a_model_module():
    prefix = "nodetools_runtime.oem.vendors.example.hgx.products."
    records = [("models", ("example", name), prefix + name) for name in ("One", "Two")]
    assert layout_issues(records, set())


def test_smc_models_have_real_independent_modules_and_common_base():
    from nodetools_runtime.oem.vendors.smc.hgx import models
    from nodetools_runtime.oem.vendors.smc.hgx.b200 import SmcB200
    from nodetools_runtime.oem.vendors.smc.hgx.b300 import SmcB300
    assert SmcB200.__module__ == "nodetools_runtime.oem.vendors.smc.hgx.b200"
    assert SmcB300.__module__ == "nodetools_runtime.oem.vendors.smc.hgx.b300"
    assert SmcB200.__bases__ == SmcB300.__bases__ == (models.SmcRedfish,)
    assert not hasattr(models, "SmcB300")
    for product, cls in [("SYS-822GS-NBRT", SmcB200), ("SYS-822GS-NB3RT", SmcB300)]:
        device = model.Device(Host("fixture", variables={
            "platform": "hgx", "oem": "smc", "system_model": product}, groups=["compute"]))
        assert type(oem.for_device(device, configured_read=True)) is cls
        assert type(oem.for_device(device, configured_read=False)) is cls


def test_registry_baseline_update_cannot_admit_a_new_shared_model():
    adapter = "nodetools_runtime.oem.vendors.hpe.generic.models.NewModel"
    row = {"registry": "_GENERIC_READ_MODELS", "key": ["hpe", "NEW"], "adapter": adapter}
    baseline = json.loads((ROOT / "tests/fixtures/vendor_registry_baseline.json").read_text())
    record = (row["registry"], tuple(row["key"]), row["adapter"])
    allowed = legacy_records(baseline + [row])
    assert record not in allowed
    assert layout_issues([record], allowed)
