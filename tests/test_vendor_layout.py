"""Coverage and compatibility gates for the vendor/NVL/model/role migration."""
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
    expected = record["fixed"]
    if record["registry"] == "_PLATFORM_MODULES" and key == ("hgx", "dgx", "compute", "b300"):
        assert expected == ["fan", "psu"]
        records = json.loads((ROOT / "docs/certified-reads.json").read_text())["records"]
        matches = [r for r in records if r["id"] == "dgx_b300_inlet"]
        assert len(matches) == 1
        cert = matches[0]
        assert cert["adapter"] == record["adapter"]
        assert cert["model"] == "DGXB300" and cert["bmc_firmware"] == "01.01.44"
        assert cert["command"] == "nodeinlet" and cert["capability"] == "inlet"
        assert cert["status"] == "verified"
        expected = [*expected, "inlet"]
    assert list(getattr(adapter, "inventory_fixed_caps", ())) == expected
    if record["registry"]=="_MODULES" and key=="giga":
        # Operator corrected the legacy fan scope to GB300 NVL, with separate RD evidence for B300.
        assert list(adapter.fan_actions)==[]
        for platform,gpu in (("nvl","gb300"),("hgx","b300")):
            scoped=oem._PLATFORM_MODULES[(platform,"gigabyte","compute",gpu)]
            assert list(scoped.fan_actions)==record["fan_actions"]
    else:
        assert list(adapter.fan_actions)==record["fan_actions"]
    if record["registry"] == "_PLATFORM_MODULES" and key == ("hgx", "dgx", "compute", "b300"):
        assert record["vm_write"] is False
        assert adapter.vm_write_supported is True
        assert adapter.vm_protocols == ("nfs",)
        assert adapter.vm_extra_actions == ("enable", "stop")
    else:
        assert adapter.vm_write_supported == record["vm_write"]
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
            if scope=="product-component":
                module=importlib.import_module(f"nodetools_runtime.oem.vendors.{vendor}.nvl.{generation}.{role}")
                assert (module if role=="powershelf" else module.ROLE) is adapter
                assert adapter.product_vendor==vendor and adapter.role==role
                continue
            if scope=="vendor-fallback":
                assert not (ROOT/"nodetools_runtime/oem/vendors"/vendor/"nvl"/generation/(role+".py")).exists()
                continue
            module=importlib.import_module(f"nodetools_runtime.oem.vendors.{vendor}.nvl.{generation}.{role}")
            assert module.ADAPTER_CLASS is type(adapter)
            assert module.REGISTRATION_SCOPE==scope

@pytest.mark.parametrize("vendor",["hpe","dell","aivres","kaytus","wiwynn"])
def test_compute_vendor_does_not_implicitly_supply_switch_or_shelf(vendor):
    for role in ("nvswitch_tray","powershelf"):
        adapter,scope=nvl_registration(oem.VENDORS,vendor,"gb300",role)
        assert adapter is None and scope=="unregistered"

def test_original_switch_and_shelf_routes_are_kept():
    assert nvl_registration(oem.VENDORS,"nvidia","gb300","nvswitch_tray")[0] is oem._PLATFORM_MODULES[("nvl","nvidia","nvswitch","gb300")]
    for vendor in ("delta","liteon","flex","megmeet"):
        assert vendor not in oem.VENDORS
    shelf,scope=nvl_registration(oem.VENDORS,"wistron","gb300","powershelf")
    assert scope=="product-component"
    assert shelf.resolve("delta") is not None
    assert type(shelf.resolve("delta")) is type(oem._PLATFORM_MODULES[("nvl","delta","powershelf","gb300")])


def test_obsolete_namespaces_and_identity_overrides_are_removed():
    base=ROOT/"nodetools_runtime/oem"
    for folder in ("hgx","nvl","generic","protocols"):
        assert not (base/folder).exists()
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module("nodetools_runtime.oem."+folder)
    assert not (base/"compat.py").exists()
    for path in base.rglob("*.py"):
        assert "preserve_legacy_identity" not in path.read_text()
    for vendor in (base/"vendors").iterdir():
        if vendor.is_dir():
            assert not (vendor/"gpu.py").exists()
            assert not (vendor/"gpu").exists()
            assert not (vendor/"server").exists()

def test_catalog_uses_agreed_categories_and_shelf_suppliers_have_no_compute():
    for data in oem.VENDORS.values():
        assert {"generic","hgx","nvl"} <= set(data)
        assert not {"server","gpu","gpu_fallback"} & set(data)
    for supplier in ("delta","flex","liteon","megmeet"):
        assert supplier not in oem.VENDORS
        assert not (ROOT/"nodetools_runtime/oem/vendors"/supplier).exists()


def test_registered_device_implementations_live_under_vendor_tree():
    for record in BASELINE:
        module,name=record["adapter"].rsplit(".",1)
        cls=getattr(importlib.import_module(module),name)
        assert "/oem/vendors/" in inspect.getfile(cls)


@pytest.mark.parametrize("vendor",["nvidia","dgx"])
@pytest.mark.parametrize("generation",["gb200","gb300"])
@pytest.mark.parametrize("role",["nvswitch","powershelf"])
@pytest.mark.parametrize("scoped",[False,True])
def test_legacy_role_routes_keep_explicit_resource_and_product_alias_semantics(vendor,generation,role,scoped):
    from nodetools_runtime.core import model
    from nodetools_runtime.core.inventory import Host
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


@pytest.mark.parametrize("vendor", [
    "dell", "hpe", "aivres", "ami", "byd", "cisco", "compal", "dgx",
    "gigabyte", "lenovo", "netweb", "smc",
])
def test_hgx_vendor_default_and_unlisted_model(vendor):
    from nodetools_runtime.core import model
    from nodetools_runtime.core.inventory import Host

    host = Host("unit", variables=dict(platform="hgx", oem=vendor, role="compute"))
    adapter = oem.for_device(model.Device(host))
    owner = "nvidia" if vendor == "dgx" else vendor
    assert type(adapter).__module__.startswith(f"nodetools_runtime.oem.vendors.{owner}.hgx")
    host.vars["system_model"] = "OTHER"
    assert oem.for_device(model.Device(host)) is adapter


@pytest.mark.parametrize("vendor,platform,product", [
    ("dell", "hgx", "PowerEdge XE9780"), ("smc", "hgx", "SYS-822GS-NB3RT"),
    ("kaytus", "hgx", "KR9288-X3-A0-F0-01"), ("aivres", "hgx", "KR9288-X3-A0-F0-01"),
    ("hpe", "generic", "ProLiant DL325 Gen10 Plus"), ("hpe", "generic", "ProLiant DL380 Gen11"),
])
def test_model_override_scoped_to_vendor_and_platform(vendor, platform, product):
    from nodetools_runtime.core import model
    from nodetools_runtime.core.inventory import Host

    def select(owner, family, name):
        host = Host("unit", variables=dict(oem=owner, platform=family, system_model=name, role="compute"))
        return oem.for_device(model.Device(host))

    chosen = select(vendor, platform, product)
    assert chosen is not select(vendor, platform, "OTHER")
    assert chosen is not select("byd", platform, product)
    assert chosen is not select(vendor, "gb300", product)


def test_dell_nvl_is_independent_of_racadm():
    import subprocess
    import sys

    subprocess.run([sys.executable, "-c", """
import sys
from nodetools_runtime.core import model
from nodetools_runtime import oem
from nodetools_runtime.core.inventory import Host
for platform in ("gb200", "gb300"):
    for role in ("compute", "nvswitch", "powershelf"):
        host = Host("unit", variables=dict(platform=platform, role=role, oem="dell"))
        adapter = oem.for_device(model.Device(host))
        assert not hasattr(adapter, "_racadm")
        if role == "compute":
            assert ".dell.nvl." in type(adapter).__module__
assert not any(name.endswith(".racadm") for name in sys.modules)
"""], cwd=ROOT, check=True)
