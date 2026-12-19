"""Preserve previously validated product roles and replay actual component contracts."""
import json
from pathlib import Path
import pytest
from nodetools_runtime.core import model
from nodetools_runtime import oem
from nodetools_runtime.core.inventory import Host
from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.oem.product_roles import NvlProductRole
from test_direct_read_contract import RECORDS, prepare

ROOT=Path(__file__).resolve().parents[1]
BASELINE=json.loads((ROOT/"docs/NVL-VALIDATED-BASELINE.json").read_text())
COMPONENT_RECORDS=[r for r in RECORDS if r["configuration"]["oem"] in ("delta","liteon","nvidia")
                   and r["configuration"]["platform"]=="nvl"
                   and r["configuration"]["generation"]=="gb300"]

def test_previously_validated_products_and_roles_cannot_disappear():
    assert {p["vendor"] for p in BASELINE["products"]}=={"smc","wistron","lenovo"}
    assert BASELINE["hardware_retest_required"] is False
    for product in BASELINE["products"]:
        assert set(product["roles"])=={"compute_tray","nvswitch_tray","powershelf"}
        roles=oem.VENDORS[product["vendor"]]["nvl"]["gb300"]
        for role,record in product["roles"].items():
            assert roles[role] is not None
            assert record["historical_validation"]=="operator-confirmed"
            assert (ROOT/record["entrypoint"]).is_file()
            if role!="compute_tray":
                if role=="nvswitch_tray":
                    assert isinstance(roles[role],NvlProductRole)
                assert roles[role].historical_validation=="operator-confirmed"

@pytest.mark.parametrize("owner,record",[
    pytest.param(owner,record,id=owner+"-"+record["id"])
    for owner in ("smc","wistron","lenovo") for record in COMPONENT_RECORDS
    if owner!="wistron" or record["configuration"]["oem"]!="liteon"
])
def test_product_component_uses_original_exact_read_contract(owner,record,monkeypatch):
    runner,host,transport=prepare(record,monkeypatch)
    config=dict(record["configuration"],product_vendor=owner)
    host=Host(host.name,host.address,config,[config["role"]])
    result=runner._one(host)
    assert result["error"] is None
    assert len(result.get("readings",result.get("lines",[])))==record["expected_rows"]
    assert transport.requests==record["direct_requests"]

@pytest.mark.parametrize("owner",["smc","wistron","lenovo"])
def test_component_supplier_is_not_inferred_from_compute_vendor(owner):
    config={"platform":"nvl","generation":"gb300","oem":owner,"product_vendor":owner}
    device=model.Device(Host("fixture","192.0.2.1",config,["powershelf"]))
    with pytest.raises(CapUnsupported,match="actual identity"):
        oem.for_device(device)

def test_wistron_historical_association_is_explicit_and_not_a_new_certificate():
    product=next(p for p in BASELINE["products"] if p["vendor"]=="wistron")
    assert product["roles"]["powershelf"]["component_oem"]=="delta"
    assert product["roles"]["nvswitch_tray"]["component_model"]=="N5500_LD"
    assert "per-capability" in BASELINE["certification_policy"]

def test_powershelf_implementations_and_layouts_are_independent():
    import ast
    shelves=[oem.VENDORS[owner]["nvl"]["gb300"]["powershelf"] for owner in ("smc","wistron","lenovo")]
    for shelf in shelves:
        source=Path(shelf.__file__)
        for cls in (shelf.DeltaPowerShelf,shelf.DeltaPowerShelfGb300):
            assert cls.__module__==shelf.__name__
        for node in ast.walk(ast.parse(source.read_text())):
            if isinstance(node,ast.ImportFrom):
                assert not ((node.module or "").startswith("nodetools_runtime.oem.vendors.")
                            and not (node.module or "").startswith(shelf.__name__))
    for left,right in zip(shelves,shelves[1:]):
        assert left.DeltaPowerShelfGb300 is not right.DeltaPowerShelfGb300
        assert left.DELTA_GB300_TEMP is not right.DELTA_GB300_TEMP
        assert left.resolve("delta") is not right.resolve("delta")


def configured_host(owner, generation, role, **options):
    from inventory_fixtures import DEFAULTS
    from nodetools_runtime.core.inventory import Inventory
    settings = dict(oem=owner, platform="nvl", gpu=generation, role=role, **options)
    text = DEFAULTS + "[rack]\nfixture-01 host=192.0.2.1\n[rack:vars]\n"
    return Inventory.from_text(text + "".join(f"{k}={v}\n" for k, v in settings.items())).get("fixture-01")


@pytest.mark.parametrize("owner,record", [
    pytest.param(owner, r, id=owner + "-" + r["id"])
    for r in RECORDS if r["configuration"].get("generation") == "gb300"
    for owner in {"smc": ["smc"], "wistron": ["wistron"], "delta": ["wistron"],
                  "nvidia": ["wistron", "nvidia"]}.get(r["configuration"]["oem"], [])
])
def test_inventory_replays_exact_requests(owner, record, monkeypatch):
    runner, _, transport = prepare(record, monkeypatch)
    config = record["configuration"]
    options = {k: v for k, v in config.items() if k.endswith("_backend")}
    host = configured_host(owner, "gb300", config["role"], **options)
    result = runner._one(host)
    assert result["error"] is None, result
    assert len(result.get("readings", result.get("lines", []))) == record["expected_rows"]
    assert transport.requests == record["direct_requests"]


@pytest.mark.parametrize("owner", ["smc", "lenovo"])
@pytest.mark.parametrize("supplier", ["delta", "liteon", "flex", "megmeet"])
def test_detected_shelf_stays_in_product(owner, supplier):
    device = model.Device(configured_host(owner, "gb300", "powershelf"))
    assert oem.for_device(device) is oem._DISCOVERED_INFRA
    device.identity = {"manufacturer": supplier}
    shelf = oem.VENDORS[owner]["nvl"]["gb300"]["powershelf"]
    assert oem.for_device(device) is shelf.resolve(supplier)
    previous = model.Device(configured_host(owner, "gb200", "powershelf"))
    previous.identity = device.identity
    assert oem.for_device(previous) is oem._DISCOVERED_INFRA


@pytest.mark.parametrize("owner,role,identity", [
    ("wistron", "powershelf", {"manufacturer": "Lite-On"}),
    ("wistron", "nvswitch", {"manufacturer": "Delta Electronics"}),
    ("lenovo", "powershelf", {"manufacturer": "Flex", "vendor": "Megmeet"}),
    ("smc", "compute", {"model": "GB200"}),
    ("smc", "nvswitch", {"model": "GB200"}),
    ("smc", "powershelf", {"model": "GB200"}),
])
def test_inventory_conflict_rejected_before_io(owner, role, identity):
    device = model.Device(configured_host(owner, "gb300", role))
    device.identity = identity
    with pytest.raises(CapUnsupported, match="conflicting"):
        oem.for_device(device)


def test_compute_conflicting_manufacturer():
    device = model.Device(configured_host("smc", "gb300", "compute"))
    device.identity = {"manufacturer": "Dell", "model": "GB300"}
    with pytest.raises(CapUnsupported, match="conflicting compute"):
        oem.for_device(device)


@pytest.mark.parametrize("owner", ["smc", "lenovo", "wistron", "nvidia"])
def test_switch_model_conflict(owner):
    device = model.Device(configured_host(owner, "gb300", "nvswitch"))
    if owner in ("smc", "lenovo"):
        device.identity = {"manufacturer": "NVIDIA"}
        assert oem.for_device(device) is oem._DISCOVERED_INFRA
    device.identity = {"model": "N5500_LD"}
    assert type(oem.for_device(device)).__name__ == "NvidiaN5500"
    device.identity = {"model": "N5200"}
    with pytest.raises(CapUnsupported, match="conflicting switch"):
        oem.for_device(device)


@pytest.mark.parametrize("owner", sorted(v for v, data in oem.VENDORS.items() if data["nvl"]))
@pytest.mark.parametrize("generation", ["gb200", "gb300"])
def test_product_matrix(owner, generation):
    for role in ("compute", "nvswitch", "powershelf"):
        device = model.Device(configured_host(owner, generation, role))
        selected = oem.for_device(device)
        entry, scope = oem.nvl_registration(oem.VENDORS, owner, generation, role)
        if scope == "product-component":
            supplier = getattr(entry, "certified_supplier", None)
            expected = entry.resolve(supplier) if supplier else oem._DISCOVERED_INFRA
        elif entry is None:
            expected = oem._NVL_COMPUTE if role == "compute" else oem._DISCOVERED_INFRA
        else:
            expected = entry
        assert selected is expected, (owner, generation, role)
        assert ("gb300" if generation == "gb200" else "gb200") not in type(selected).__module__


@pytest.mark.parametrize("owner", ["smc", "lenovo"])
@pytest.mark.parametrize("record", [
    r for r in COMPONENT_RECORDS if r["capability"] == "temp"
], ids=lambda r: r["id"])
def test_observed_component_through_runner(owner, record, monkeypatch):
    from nodetools_runtime.core import runtime

    runner, _, transport = prepare(record, monkeypatch)
    config = record["configuration"]
    options = {k: v for k, v in config.items() if k.endswith("_backend")}
    host = configured_host(owner, "gb300", config["role"], **options)
    observed = {"manufacturer": config["oem"]}
    if config["role"] == "nvswitch":
        observed["model"] = "N5500_LD"

    def load(device):
        device.identity = observed

    monkeypatch.setattr(runtime.scan, "load", load)
    result = runner._one(host)
    assert result["error"] is None, result
    assert len(result["readings"]) == record["expected_rows"]
    assert transport.requests == record["direct_requests"]


def test_conflicting_shelf_stops_before_sensor_requests(monkeypatch):
    from nodetools_runtime.core import runtime

    record = next(r for r in COMPONENT_RECORDS if r["configuration"]["oem"] == "delta"
                  and r["capability"] == "temp")
    runner, _, transport = prepare(record, monkeypatch)
    host = configured_host("wistron", "gb300", "powershelf")
    runner.options.no_cache = True
    monkeypatch.setattr(runtime.scan, "read_identity", lambda *args: {"manufacturer": "Lite-On"})
    result = runner._one(host)
    assert "conflicting component" in result["error"]
    assert not transport.requests
