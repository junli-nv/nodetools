"""Preserve previously validated product roles and replay actual component contracts."""
import json
from pathlib import Path
import pytest
from nodetools_runtime import model, oem
from nodetools_runtime.inventory import Host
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
                assert not (node.module or "").startswith("nodetools_runtime.oem.protocols.")
                assert not ((node.module or "").startswith("nodetools_runtime.oem.vendors.")
                            and not (node.module or "").startswith(shelf.__name__))
    for left,right in zip(shelves,shelves[1:]):
        assert left.DeltaPowerShelfGb300 is not right.DeltaPowerShelfGb300
        assert left.DELTA_GB300_TEMP is not right.DELTA_GB300_TEMP
        assert left.resolve("delta") is not right.resolve("delta")
    base=ROOT/"nodetools_runtime/oem/protocols"
    for obsolete in ("delta","liteon.py","flex.py","megmeet.py"):
        assert not (base/obsolete).exists()
