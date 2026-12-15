from nodetools_runtime.inventory import Inventory, generate_from_hostslist
from nodetools_runtime.inventory_import import plan_import


def test_dell_bom_and_role(tmp_path):
    path = tmp_path / "hosts.list"
    path.write_text("\ufeffdell gpu01 192.0.2.1\nDELL gpu02 192.0.2.2\nSwitch sw 192.0.2.3\n")
    for text in (generate_from_hostslist(path), plan_import("", path)[0]):
        inv = Inventory.from_text(text)
        for name in ("gpu01", "gpu02"):
            assert inv.get(name).role == "compute"
            assert "DELL" in inv.get(name).groups
        assert inv.get("sw").role == "nvswitch"
        assert not plan_import(text, path)[1]
