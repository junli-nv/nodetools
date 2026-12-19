from inventory_fixtures import NVL
import textwrap

from nodetools_runtime.commands import hosts
from nodetools_runtime import cli

SAMPLE = textwrap.dedent(
    """
    [compute:vars]
    role=compute
    [compute]
    vdc1-t10-gpu-cp-01 host=10.0.0.1
    vdc1-t10-gpu-cp-02 host=10.0.0.2

    [powershelf:vars]
    role=powershelf
    [powershelf]
    vdc1-t10-gpu-pwr-01 host=10.0.2.1
    """
)


def _inv(tmp_path):
    path = tmp_path / "inv.ini"
    path.write_text(NVL + SAMPLE)
    return str(path)


def test_bare_command_prints_help_not_error(capsys):
    for command in ("scan", "nodepower", "nodefan", "nodeboot", "ping"):
        rc = cli.main([command])
        captured = capsys.readouterr()
        assert rc == 0, command
        assert "usage:" in captured.out, command
        assert captured.err == "", command


def test_bare_list_defaults_to_all(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("NODETOOLS_INVENTORY", _inv(tmp_path))
    rc = cli.main(["list"])
    out = capsys.readouterr()
    assert rc == 0
    assert "   PhysicalNode: vdc1-t10-gpu-cp-[01-02]" in out.out
    assert "     PowerShelf: vdc1-t10-gpu-pwr-01" in out.out


def test_bare_ping_prints_help_not_error(capsys):
    rc = cli.main(["ping"])
    captured = capsys.readouterr()
    assert rc == 0
    assert "usage:" in captured.out
    assert captured.err == ""


def test_list_all_aggregated(tmp_path, capsys):
    rc = cli.main(["list", "-i", _inv(tmp_path)])
    out = capsys.readouterr()
    assert rc == 0
    assert "   PhysicalNode: vdc1-t10-gpu-cp-[01-02]" in out.out
    assert "     PowerShelf: vdc1-t10-gpu-pwr-01" in out.out
    assert out.err == ""


def test_list_group_long(tmp_path, capsys):
    rc = cli.main(["list", "compute", "-i", _inv(tmp_path), "--long"])
    out = capsys.readouterr()
    assert rc == 0
    assert "vdc1-t10-gpu-cp-01: compute 10.0.0.1" in out.out
    assert "powershelf" not in out.out


def test_ping_aggregated(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(hosts.reach, "ping", lambda ip, timeout=1.0: ip == "10.0.0.1")
    rc = cli.main(["ping", "compute", "-i", _inv(tmp_path)])
    out = capsys.readouterr()
    assert rc == 0
    assert "----------------\nvdc1-t10-gpu-cp-01\n----------------\nBMC pingable" in out.out
    assert (
        "----------------\nvdc1-t10-gpu-cp-02\n----------------\nBMC unreachable"
        in out.out
    )


def test_ping_long_per_host(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(hosts.reach, "ping", lambda ip, timeout=1.0: ip == "10.0.0.1")
    rc = cli.main(["ping", "compute", "-i", _inv(tmp_path), "--long"])
    out = capsys.readouterr()
    assert rc == 0
    assert "vdc1-t10-gpu-cp-01: BMC pingable" in out.out
    assert "vdc1-t10-gpu-cp-02: BMC unreachable" in out.out


def test_ping_default_all(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(hosts.reach, "ping", lambda ip, timeout=1.0: ip == "10.0.0.1")
    rc = cli.main(["ping", "-i", _inv(tmp_path)])
    out = capsys.readouterr()
    assert rc == 0
    assert "----------------\nvdc1-t10-gpu-cp-01\n----------------\nBMC pingable" in out.out
    assert (
        "----------------\nvdc1-t10-gpu-cp-02,vdc1-t10-gpu-pwr-01\n----------------\n"
        "BMC unreachable" in out.out
    )


def test_ping_reports_fast_host_before_slow_host(tmp_path, monkeypatch, capsys):
    from threading import Event
    import builtins
    original = builtins.print
    for flag in ("--long", "--json"):
        released = Event()

        def emit(*args, **kwargs):
            original(*args, **kwargs)
            if "gpu-cp-02" in str(args) and kwargs.get("flush"):
                released.set()

        def probe(ip, timeout):
            if ip == "10.0.0.1":
                assert released.wait(3), "output was held until the slow host completed"
                return False
            return True

        monkeypatch.setattr(builtins, "print", emit)
        monkeypatch.setattr(hosts.reach, "ping", probe)
        assert cli.main(["ping", "compute", "-i", _inv(tmp_path), "--jobs", "2", flag]) == 0
        rows = capsys.readouterr().out.splitlines()
        assert len(rows) == 2 and "gpu-cp-02" in rows[0] and "gpu-cp-01" in rows[1]
