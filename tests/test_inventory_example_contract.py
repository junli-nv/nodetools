"""The single example remains useful, role-safe and vendor-complete without hardware."""
from pathlib import Path
import ipaddress
from nodetools_runtime.core import model
from nodetools_runtime import oem
from nodetools_runtime.core.inventory import Inventory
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
            assert (vendor, "nvl", role) in supplied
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


def test_gpu_does_not_select_architecture():
    from inventory_fixtures import DEFAULTS
    for platform in ("hgx", "nvl", "generic"):
        for gpu in ("", "L20", "rtx", "my-own-label", "gb300", "B300"):
            text = DEFAULTS + f"[lab]\nunit host=192.0.2.1 platform={platform} role=compute\n"
            if gpu:
                text += f"[lab:vars]\ngpu={gpu}\n"
            device = model.Device(Inventory.from_text(text).get("unit"))
            assert model.platform_for(device) == platform
            assert hasattr(oem.for_device(device), "psu_policy") == (platform == "hgx" and gpu == "B300")


def test_dell_b300_direct_policy():
    from nodetools_runtime.core import runtime
    from types import SimpleNamespace
    host = Inventory.from_file(ROOT / "inventory.example.ini").get("dell-gpu01")
    assert host.get("gpu") == "b300" and not host.get("system_model")
    for policy in (False, True):
        options = SimpleNamespace(action=None, psu_mode=policy)
        assert not runtime.Runner("psu", options)._needs_profile(host)
    device = model.Device(host)
    assert hasattr(oem.for_device(device), "psu_policy")
    monitor = runtime.Runner("monitor", options)
    assert monitor._result(host, device=device)["model"] == "PowerEdge XE9780"
    device.identity = {"model": "Other system"}
    assert monitor._result(host, device=device)["model"] == "Other system"
    assert not hasattr(oem.for_device(device), "psu_policy")


def test_example_credentials_by_role():
    inv = Inventory.from_file(str(ROOT / "inventory.example.ini"))
    for host in inv.hosts.values():
        if host.role == "switch":
            continue
        assert host.get("bmc_username") and host.get("bmc_password")
        for key in ("ipmi_bmc_username", "ipmi_bmc_password"):
            assert bool(host.get(key)) == (host.role == "compute")
        for key in ("nvswitch_os_user", "nvswitch_os_password"):
            assert bool(host.get(key)) == (host.role == "nvswitch")


def test_missing_ipmi_credentials_stop_before_launch():
    from unittest.mock import patch
    import pytest
    from nodetools_runtime.errors import TransportError
    from nodetools_runtime.transport.ipmi import Ipmi

    with patch("nodetools_runtime.transport.ipmi.subprocess.run") as run:
        client = Ipmi("bmc.example.test", None, None, tool="ipmitool")
        with pytest.raises(TransportError, match="IPMI credentials are missing"):
            client.run("fru", "print", "0")
        run.assert_not_called()
