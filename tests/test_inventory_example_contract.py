"""The single example remains useful, role-safe and vendor-complete without hardware."""
from pathlib import Path
import ipaddress
import pytest
from nodetools_runtime import model,oem
from nodetools_runtime.inventory import Inventory
ROOT=Path(__file__).resolve().parents[1]

def test_one_example_parses_every_vendor_and_retains_nvl_roles():
    assert {p.name for p in ROOT.glob("inventory*.example.ini")}=={"inventory.example.ini"}
    inv=Inventory.from_file(str(ROOT/"inventory.example.ini"))
    supplied=set()
    for host in inv.hosts.values():
        if host.role=="switch":
            continue
        address=ipaddress.ip_address(host.address)
        assert any(address in ipaddress.ip_network(net) for net in ("192.0.2.0/24", "198.51.100.0/24"))
        if host.role in ("nvswitch","powershelf"):
            assert host.get("platform")=="nvl"
            assert host.get("product_vendor") in ("smc","wistron","lenovo")
        if "CHANGE_ME_COMPONENT_OEM" in host.get("oem",""):
            with pytest.raises(ValueError, match="Unsupported inventory OEM"):
                oem.for_device(model.Device(host))
            continue
        adapter=oem.for_device(model.Device(host))
        if host.role=="powershelf":
            assert f'.vendors.{host.get("product_vendor")}.nvl.gb300.powershelf' in type(adapter).__module__
        if host.role=="compute":
            supplied.add(oem.catalog.VENDOR_NAMES.get(model.odm_for(model.Device(host)),model.odm_for(model.Device(host))))
    assert set(oem.VENDORS)<=supplied
    for owner in ("smc","wistron","lenovo"):
        assert {h.role for h in inv.hosts.values() if h.get("product_vendor")==owner}=={"compute","nvswitch","powershelf"}

def test_role_group_membership_matches_command_prefixes():
    inv=Inventory.from_file(str(ROOT/"inventory.example.ini"))
    for group in ("compute","nvswitch","powershelf"):
        assert inv.members(group)
        assert all(inv.hosts[name].role==group for name in inv.members(group))
