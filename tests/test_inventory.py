from inventory_fixtures import DEFAULTS, NVL
import textwrap

from nodetools_runtime.core.inventory import Inventory, CREDENTIALS

SAMPLE = textwrap.dedent(
    """
    [compute:vars]
    role=compute
    [compute]
    cp-01 host=10.0.0.1
    cp-02 bmc_ip=10.0.0.2 bmc_username=admin

    [compute:vars]
    bmc_username=root
    bmc_password=0penBmc

    [powershelf:vars]
    role=powershelf
    [powershelf]
    pwr-01 host=10.0.1.1

    [all:vars]
    timeout=5

    [nodehealth:defaults]
    jobs=4
    summary=false
    """
)


def test_groups_and_addresses():
    inv = Inventory.from_text(NVL + SAMPLE)
    assert inv.members("compute") == ["cp-01", "cp-02"]
    assert inv.get("cp-01").address == "10.0.0.1"
    assert inv.get("cp-02").address == "10.0.0.2"


def test_role_from_group_and_name():
    inv = Inventory.from_text(NVL + SAMPLE)
    assert inv.get("cp-01").role == "compute"
    assert inv.get("pwr-01").role == "powershelf"


def test_variable_precedence():
    inv = Inventory.from_text(NVL + SAMPLE)
    # group :vars overrides all:vars
    assert inv.get("cp-01").get("bmc_username") == "root"
    # per-host inline overrides group :vars
    assert inv.get("cp-02").get("bmc_username") == "admin"


def test_defaults():
    inv = Inventory.from_text(NVL + SAMPLE)
    assert inv.default("jobs") == "4"
    assert inv.default_bool("summary", True) is False


def test_hash_comments_are_ignored():
    text = textwrap.dedent(
        """
        # whole-line comment
        ; semicolon comment
        [compute:vars]
    role=compute
    [compute]
        cp-01 host=10.0.0.1   # inline comment
        # cp-99 host=10.0.0.99 (commented-out host)
        cp-02 host=10.0.0.2
        """
    )
    inv = Inventory.from_text(DEFAULTS + text)
    assert inv.members("compute") == ["cp-01", "cp-02"]
    assert inv.get("cp-01").address == "10.0.0.1"
    assert inv.get("cp-99") is None


def test_custom_role_group_and_inline_overrides():
    from types import SimpleNamespace

    from nodetools_runtime.commands.context import _role_hosts

    inv = Inventory.from_text(DEFAULTS + """
    [all:vars]
    oem=dell

    [dell_nvl]
    tray-01 host=192.0.2.20
    tray-02 host=192.0.2.21 platform=hgx oem=lenovo

    [dell_nvl:vars]
    role=compute
    platform=nvl
    gpu=gb300

    [rack]
    tray-02
    """)
    assert inv.get("tray-01").get("platform") == "nvl"
    assert inv.get("tray-02").get("platform") == "hgx"
    assert inv.get("tray-02").get("oem") == "lenovo"
    assert [host.name for host in _role_hosts(SimpleNamespace(), inv, "compute")] == [
        "tray-01", "tray-02"
    ]


def test_group_ranges_are_membership_only():
    from nodetools_runtime.errors import InventoryError

    definitions = DEFAULTS + "[compute]\nHGX061 host=192.0.2.10\nHGX062 host=192.0.2.11\n"
    result = Inventory.from_text("[POD]\nHGX[061-062],HGX061\n" + definitions)
    assert result.members("POD") == ["HGX061", "HGX062"]
    assert result.get("HGX061").address == "192.0.2.10"
    assert result.get("HGX061").role == "compute"
    for line, detail in (("HGX[061-063]", "undefined host HGX063"),
                         ("HGX[061-062] host=192.0.2.20", "membership-only")):
        try:
            Inventory.from_text(definitions + "[POD]\n" + line)
        except InventoryError as exc:
            assert detail in str(exc)
        else:
            raise AssertionError(f"accepted invalid line: {line}")


def test_inventory_path_priority(tmp_path, monkeypatch):
    from nodetools_runtime import config

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("NODETOOLS_INVENTORY", raising=False)
    base = tmp_path / "tools"
    (base / "nodetools_runtime").mkdir(parents=True)
    monkeypatch.setattr(config, "__file__", str(base / "nodetools_runtime/config.py"))
    (base / "inventory.ini").touch()
    assert config.inventory_path() == str(base / "inventory.ini")
    local = tmp_path / "inventory.ini"
    local.touch()
    assert config.inventory_path() == str(base / "inventory.ini")
    (base / "inventory.ini").unlink()
    assert config.inventory_path() == str(base / "inventory.ini")
    monkeypatch.setenv("NODETOOLS_INVENTORY", "site.ini")
    assert config.inventory_path() == "site.ini"
    assert config.inventory_path("manual.ini") == "manual.ini"
