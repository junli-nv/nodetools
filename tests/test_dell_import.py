from nodetools_runtime.core.inventory import Inventory, CREDENTIALS
from nodetools_runtime.core.inventory_import import plan_import


def test_dell_bom_and_role(tmp_path):
    path = tmp_path / "hosts.list"
    path.write_text("\ufeffdell gpu01 192.0.2.1\nDELL gpu02 192.0.2.2\nSwitch sw 192.0.2.3\n")
    opts = dict(oem="dell", platform="nvl", gpu="gb300", credentials=dict.fromkeys(CREDENTIALS, "fixture"))
    text = plan_import("", path, **opts)[0]
    inv = Inventory.from_text(text)
    for name in ("gpu01", "gpu02"):
        assert inv.get(name).role == "compute"
        assert inv.get(name).get("oem") == "dell"
    assert inv.get("sw").role == "nvswitch"
    assert not plan_import(text, path, **opts)[1]
