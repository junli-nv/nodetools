from inventory_fixtures import DEFAULTS

import pytest

from nodetools_runtime import cli
from nodetools_runtime.core.inventory import Inventory


def sources(tmp_path, password="rf-secret"):
    hosts = tmp_path / "hosts.list"
    hosts.write_text("SMC-POD1 HGX001 192.0.2.1\nSwitch sw01 192.0.2.2\n")
    passwd = tmp_path / "password.sh"
    passwd.write_text(
        "export bmc_username=rf-user\n"
        f"export bmc_password={password}\n"
        "export ipmi_bmc_username=ipmi-user\n"
        "export ipmi_bmc_password=ipmi-secret\n")
    return hosts, passwd


def test_import_creates_default_without_touch_or_environment_override(tmp_path, monkeypatch, capsys):
    hosts, passwd = sources(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NODETOOLS_INVENTORY", "inventory.txt")
    assert cli.main(["inventory", "import", "--oem", "smc", "--platform", "nvl", "--gpu", "gb300", str(hosts), str(passwd)]) == 0
    target = tmp_path / "inventory.ini"
    assert not (tmp_path / "inventory.txt").exists()
    inv = Inventory.from_file(target)
    host = inv.get("HGX001")
    assert host.address == "192.0.2.1"
    assert "SMC-POD1" in host.groups
    assert host.get("bmc_username") == "rf-user"
    assert host.get("bmc_password") == "rf-secret"
    assert host.get("ipmi_bmc_username") == "ipmi-user"
    assert host.get("ipmi_bmc_password") == "ipmi-secret"
    assert inv.get("sw01").role == "nvswitch"
    assert target.stat().st_mode & 0o777 == 0o600
    before = target.read_bytes()
    assert cli.main(["inventory", "import", "--oem", "smc", "--platform", "nvl", "--gpu", "gb300", str(hosts), str(passwd)]) == 0
    assert target.read_bytes() == before
    output = capsys.readouterr().out
    assert "rf-secret" not in output and "ipmi-secret" not in output
    assert cli.main(["inventory", "show", str(target)]) == 0


@pytest.mark.parametrize("exists", [False, True])
def test_invalid_credentials_leave_target_intact(tmp_path, exists):
    hosts, passwd = sources(tmp_path, password="'unclosed")
    target = tmp_path / "inventory.ini"
    if exists:
        target.write_text("[compute]\nold host=192.0.2.99\n")
    before = target.read_bytes() if exists else None
    assert cli.main(["inventory", "import", "--oem", "smc", "--platform", "nvl", "--gpu", "gb300", str(hosts), str(passwd), str(target)]) == 1
    assert (target.read_bytes() if target.exists() else None) == before


def test_merge_preserves_host_settings_and_conflicting_address(tmp_path):
    hosts, passwd = sources(tmp_path)
    target = tmp_path / "lab.ini"
    target.write_text(DEFAULTS + "[compute]\nHGX001 host=192.0.2.99 oem=smc platform=nvl gpu=gb300 role=compute note=keep\n")
    target.chmod(0o644)
    assert cli.main(["inventory", "import", "--oem", "smc", "--platform", "nvl", "--gpu", "gb300", str(hosts), str(passwd), str(target)]) == 0
    host = Inventory.from_file(target).get("HGX001")
    assert host.address == "192.0.2.99" and host.get("note") == "keep"
    assert target.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("key", [
    "oem", "platform", "bmc_username", "bmc_password",
    "ipmi_bmc_username", "ipmi_bmc_password",
])
def test_each_required_field(key):
    from nodetools_runtime.errors import InventoryError
    text = "\n".join(s for s in DEFAULTS.splitlines() if not s.startswith(key + "="))
    with pytest.raises(InventoryError, match=key):
        Inventory.from_text(text + "\n[lab]\nnode host=192.0.2.1\n")


@pytest.mark.parametrize("setting", [
    "system_model=PowerEdge", "model=b300", "generation=b300", "product_vendor=dell", "bmc_user=old",
    "platform=nvl", "platform=gb200", "role=powershelf", "oem=delta",
])
def test_reject_invalid_host_setting(setting):
    from nodetools_runtime.errors import InventoryError
    with pytest.raises(InventoryError):
        Inventory.from_text(DEFAULTS + "[lab]\nnode host=192.0.2.1 " + setting)


@pytest.mark.parametrize("row", [
    "unknown cp 192.0.2.1", "dell cp 192.0.2.1", "PhysicalNode cp",
    "SMC cp 192.0.2.1 a b", "Switch sw 192.0.2.2", "PowerShelf ps 192.0.2.3",
    "SMC cp 192.0.2.1\nSMC cp 192.0.2.2",
])
def test_bad_batch_is_atomic(tmp_path, row):
    from nodetools_runtime.errors import InventoryError
    from nodetools_runtime.core.inventory_import import import_hostslist
    hosts, passwd = sources(tmp_path)
    hosts.write_text("SMC first 192.0.2.4\n" + row)
    target = tmp_path / "lab.ini"
    target.write_text(DEFAULTS + "[lab]\nold host=192.0.2.9\n")
    before = target.read_bytes()
    with pytest.raises(InventoryError):
        import_hostslist(hosts, target, oem="smc", platform="hgx",
                         passwd_file=passwd, apply=True)
    assert target.read_bytes() == before


def test_mixed_generations_and_pod_restoration(tmp_path):
    from nodetools_runtime.core.inventory_import import plan_import
    from nodetools_runtime.core.inventory_import import read_credentials
    hosts, passwd = sources(tmp_path)
    opts = dict(oem="smc", credentials=read_credentials(passwd))
    hosts.write_text("PhysicalNode a 192.0.2.1\nSwitch b 192.0.2.2\n")
    first = plan_import("", hosts, platform="nvl", gpu="gb200", **opts)[0]
    hosts.write_text("SMC-POD1 a 192.0.2.1\nSwitch b 192.0.2.2\n")
    second = plan_import(first, hosts, platform="nvl", gpu="gb200", **opts)[0]
    hosts.write_text("PhysicalNode c 192.0.2.3\nSwitch d 192.0.2.4\n")
    final = plan_import(second, hosts, platform="nvl", gpu="gb300", **opts)[0]
    assert plan_import(final, hosts, platform="nvl", gpu="gb300", **opts)[0] == final
    inv = Inventory.from_text(final)
    assert inv.members("SMC-POD1") == ["a"]
    assert [inv.get(k).get("gpu") for k in "abcd"] == ["gb200"] * 2 + ["gb300"] * 2
    assert set(inv.members("nvswitch")) == {"b", "d"}


def test_free_gpu_labels_keep_hgx_batches_separate(tmp_path):
    from nodetools_runtime.core.inventory_import import plan_import
    from nodetools_runtime.core.inventory import CREDENTIALS
    hosts = tmp_path / "hosts.list"
    text = ""
    labels = ["L20", "rtx", "My-GPU", ""]
    for i, label in enumerate(labels, 1):
        hosts.write_text(f"PhysicalNode gpu{i} 192.0.2.{i}\n")
        opts = dict(oem="dell", platform="hgx", gpu=label, credentials=dict.fromkeys(CREDENTIALS, "fixture"))
        text = plan_import(text, hosts, **opts)[0]
        assert plan_import(text, hosts, **opts)[0] == text
    inv = Inventory.from_text(text)
    for i, label in enumerate(labels, 1):
        assert inv.get(f"gpu{i}").get("gpu", "") == label.lower()
