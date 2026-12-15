"""The single example remains useful, role-safe and vendor-complete without hardware."""
from pathlib import Path
import ipaddress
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
        device = model.Device(host)
        assert oem.for_device(device) is not None
        supplied.add((host.get("oem"), host.get("platform"), host.role))
        if host.role != "compute":
            assert model.generation_for(device) == "gb300"
    for vendor in ("smc", "wistron", "lenovo"):
        for role in ("compute", "nvswitch", "powershelf"):
            assert (vendor, "gb300", role) in supplied
    for vendor in ("dell", "smc", "aivres", "kaytus"):
        assert (vendor, "hgx", "compute") in supplied
    assert ("hpe", "generic", "compute") in supplied


def test_role_group_membership_matches_command_prefixes():
    inv=Inventory.from_file(str(ROOT/"inventory.example.ini"))
    for group in ("compute","nvswitch","powershelf"):
        assert inv.members(group)
        assert all(inv.hosts[name].role==group for name in inv.members(group))


def test_dell_only_subset():
    import configparser
    import io
    config = configparser.ConfigParser(interpolation=None)
    config.read(ROOT / "inventory.example.ini")
    for section in config.sections():
        if section not in ("all:vars", "dell_hgx", "dell_hgx:vars"):
            config.remove_section(section)
    text = io.StringIO()
    config.write(text, space_around_delimiters=False)
    inv = Inventory.from_text(text.getvalue())
    assert inv.hosts
    for host in inv.hosts.values():
        assert host.role == "compute" and host.get("oem") == "dell"
        assert model.platform_for(model.Device(host)) == "hgx"
