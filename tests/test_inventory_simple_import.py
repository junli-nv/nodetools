
import pytest

from nodetools_runtime import cli
from nodetools_runtime.inventory import Inventory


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
    assert cli.main(["inventory", "import", str(hosts), str(passwd)]) == 0
    target = tmp_path / "inventory.ini"
    assert not (tmp_path / "inventory.txt").exists()
    inv = Inventory.from_file(target)
    host = inv.get("HGX001")
    assert host.address == "192.0.2.1"
    assert "SMC-POD1" in host.groups
    assert host.get("bmc_user") == "rf-user"
    assert host.get("bmc_password") == "rf-secret"
    assert host.get("ipmi_bmc_username") == "ipmi-user"
    assert host.get("ipmi_bmc_password") == "ipmi-secret"
    assert inv.get("sw01").role == "nvswitch"
    assert target.stat().st_mode & 0o777 == 0o600
    before = target.read_bytes()
    assert cli.main(["inventory", "import", str(hosts), str(passwd)]) == 0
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
    assert cli.main(["inventory", "import", str(hosts), str(passwd), str(target)]) == 1
    assert (target.read_bytes() if target.exists() else None) == before


def test_merge_preserves_host_settings_and_conflicting_address(tmp_path):
    hosts, passwd = sources(tmp_path)
    target = tmp_path / "lab.ini"
    target.write_text("[compute]\nHGX001 host=192.0.2.99 oem=smc note=keep\n")
    target.chmod(0o644)
    assert cli.main(["inventory", "import", str(hosts), str(passwd), str(target)]) == 0
    host = Inventory.from_file(target).get("HGX001")
    assert host.address == "192.0.2.99" and host.get("note") == "keep"
    assert target.stat().st_mode & 0o777 == 0o600
