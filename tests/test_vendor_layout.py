"""Coverage and compatibility gates for the vendor/NVL/model/role migration."""
import ast
import importlib
import inspect
import json
import pickle
from pathlib import Path
import pytest
from nodetools_runtime import oem
from nodetools_runtime.oem.catalog import NVL_ROLES, nvl_registration
ROOT = Path(__file__).resolve().parents[1]
BASELINE = json.loads((ROOT/"tests/fixtures/vendor_registry_baseline.json").read_text())

@pytest.mark.parametrize("record", BASELINE, ids=lambda r:r["registry"]+":"+str(r["key"]))
def test_every_existing_registration_and_capability_is_preserved(record):
    key=tuple(record["key"]) if isinstance(record["key"],list) else record["key"]
    adapter=getattr(oem,record["registry"])[key]
    assert type(adapter).__module__+"."+type(adapter).__name__==record["adapter"]
    assert list(getattr(adapter,"inventory_fixed_caps",()))==record["fixed"]
    assert list(adapter.fan_actions)==record["fan_actions"]
    assert adapter.vm_write_supported==record["vm_write"]
    assert type(pickle.loads(pickle.dumps(adapter))) is type(adapter)

@pytest.mark.parametrize("vendor", [v for v,d in oem.VENDORS.items() if d["nvl"]])
def test_every_nvl_model_accounts_for_all_roles_without_inventing_support(vendor):
    data=oem.VENDORS[vendor]
    assert {"gb200","gb300"} <= set(data["nvl"])
    for generation,roles in data["nvl"].items():
        assert set(roles)==set(NVL_ROLES)
        for role in NVL_ROLES:
            adapter,scope=nvl_registration(oem.VENDORS,vendor,generation,role)
            if adapter is None:
                assert scope=="unregistered" and role not in data["nvl_fallbacks"]
                continue
            module=importlib.import_module(f"nodetools_runtime.oem.vendors.{vendor}.nvl.{generation}.{role}")
            assert module.ADAPTER_CLASS is type(adapter)
            assert module.REGISTRATION_SCOPE==scope

@pytest.mark.parametrize("vendor",["smc","hpe","dell","lenovo","aivres","kaytus","wiwynn","wistron"])
def test_compute_vendor_does_not_implicitly_supply_switch_or_shelf(vendor):
    for role in ("nvswitch_tray","powershelf"):
        adapter,scope=nvl_registration(oem.VENDORS,vendor,"gb300",role)
        assert adapter is None and scope=="unregistered"

def test_original_switch_and_shelf_routes_are_kept():
    assert nvl_registration(oem.VENDORS,"nvidia","gb300","nvswitch_tray")[0] is oem._PLATFORM_MODULES[("nvl","nvidia","nvswitch","gb300")]
    assert nvl_registration(oem.VENDORS,"delta","gb300","powershelf")[0] is oem._PLATFORM_MODULES[("nvl","delta","powershelf","gb300")]
    for vendor in ("liteon","flex","megmeet"):
        assert nvl_registration(oem.VENDORS,vendor,"gb300","powershelf")[0] is oem._ROLE_MODULES[(vendor,"powershelf")]

def test_legacy_platform_directories_are_only_compatibility_aliases():
    for folder in ("hgx","nvl","generic"):
        for path in (ROOT/"nodetools_runtime/oem"/folder).glob("*.py"):
            if path.name=="__init__.py": continue
            tree=ast.parse(path.read_text())
            assert not any(isinstance(n,(ast.ClassDef,ast.FunctionDef)) for n in tree.body),path
            assert "_sys.modules[__name__]" in path.read_text()

def test_registered_device_implementations_live_under_vendor_tree():
    for record in BASELINE:
        module,name=record["adapter"].rsplit(".",1)
        cls=getattr(importlib.import_module(module),name)
        assert "/oem/vendors/" in inspect.getfile(cls) or cls.__module__.endswith(".ami")


@pytest.mark.parametrize("vendor",["nvidia","dgx"])
@pytest.mark.parametrize("generation",["gb200","gb300"])
@pytest.mark.parametrize("role",["nvswitch","powershelf"])
@pytest.mark.parametrize("scoped",[False,True])
def test_legacy_role_routes_keep_explicit_resource_and_product_alias_semantics(vendor,generation,role,scoped):
    from nodetools_runtime import model
    from nodetools_runtime.inventory import Host
    config={"platform":"nvl","oem":vendor,"generation":generation}
    if scoped:
        config["manager_id"]="selected"
        config["chassis_id"]="selected"
    device=model.Device(Host("fixture","192.0.2.1",config,[role]))
    if vendor=="nvidia" and generation=="gb300" and role=="nvswitch":
        expected=oem._PLATFORM_MODULES[("nvl","nvidia","nvswitch","gb300")]
    elif scoped:
        expected=oem._DISCOVERED_INFRA
    else:
        expected=oem.get("gb200")
    assert oem.for_device(device) is expected
