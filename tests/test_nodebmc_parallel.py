import threading
from unittest.mock import Mock

import pytest
from inventory_fixtures import DEFAULTS
from nodetools_runtime import cli, oem
from nodetools_runtime.commands import firmware_cli


@pytest.mark.parametrize("configured,flags,expected", [(None, [], 18), (3, [], 3), (3, ["--jobs", "2"], 2)])
def test_role_parallel(tmp_path, monkeypatch, configured, flags, expected):
    inv = tmp_path / "inventory.ini"
    defaults = f"[nodehealth:defaults]\njobs={configured}\n" if configured else ""
    names = [f"node{i}" for i in range(1, 145)]
    inv.write_text(DEFAULTS + defaults + "[compute]\n" +
                   "".join(f"{n} host=192.0.2.{i}\n" for i, n in enumerate(names, 1)))
    seen = []
    gate = threading.Barrier(expected, timeout=5)

    def build(host, options, **kwargs):
        assert options.jobs == expected
        return Mock(node=host.name)

    def role(device, op, user, value):
        assert (op, user, value) == ("role", "root", "Administrator")
        seen.append(device.node)
        gate.wait()
        return ["mock"]

    monkeypatch.setattr(firmware_cli, "build_device", build)
    monkeypatch.setattr(oem, "for_device", lambda device: Mock(bmc_account=role))
    assert cli.main(["nodebmc", ",".join(names), "account", "role", "root", "Administrator",
                     "-i", str(inv), *flags]) == 0
    assert sorted(seen) == sorted(names)


def test_shared_address_rejected(tmp_path, monkeypatch, capsys):
    inv = tmp_path / "inventory.ini"
    inv.write_text(DEFAULTS + "[compute]\na host=192.0.2.1\nb host=192.0.2.1\n")
    build = Mock()
    monkeypatch.setattr(firmware_cli, "build_device", build)
    assert cli.main(["nodebmc", "a,b", "account", "role", "root", "Administrator", "-i", str(inv)]) != 0
    assert "share a BMC address" in capsys.readouterr().err
    build.assert_not_called()
