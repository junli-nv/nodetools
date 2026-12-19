import hashlib
import tarfile
import os
from pathlib import Path
import subprocess
from unittest.mock import Mock

import pytest

from inventory_fixtures import DEFAULTS
from nodetools_runtime import cli
from nodetools_runtime.core import runtime, scan
from nodetools_runtime.oem.vendors.lenovo.hgx import onecli


@pytest.mark.parametrize("case", ["ok", "missing", "failed", "timeout"])
def test_reseat(tmp_path, monkeypatch, capsys, case):
    inv = tmp_path / "inventory.ini"
    defaults = DEFAULTS.replace("oem=dell", "oem=lenovo").replace(
        "\nbmc_password=fixture", "\nbmc_password=secret-marker"
    )
    inv.write_text(defaults + "[compute]\nn1 host=192.0.2.1\n")
    monkeypatch.setattr(runtime, "Ipmi", lambda *a, **k: Mock(transport_errors=0))
    monkeypatch.setattr(scan, "load", lambda *a: None)
    monkeypatch.setattr(onecli, "shutil", Mock(which=Mock(
        return_value=None if case == "missing" else "/mock/onecli")))
    run = Mock(return_value=subprocess.CompletedProcess([], 9 if case == "failed" else 0))
    if case == "timeout":
        run.side_effect = subprocess.TimeoutExpired("secret-marker", 5)
    monkeypatch.setattr(subprocess, "run", run)
    rc = cli.main(["nodepower", "n1", "reseat", "-i", str(inv), "--timeout", "5", "-x"])
    result = capsys.readouterr()
    output = result.out + result.err
    assert "secret-marker" not in output
    assert rc == (0 if case == "ok" else 1)
    if case == "missing":
        run.assert_not_called()
        assert "ins-onecli.sh --install" in output
        return
    run.assert_called_once()
    assert run.call_args.args[0] == [
        "/mock/onecli", "ospower", "acpower", "--bmc", "fixture:secret-marker@192.0.2.1"]
    assert run.call_args.kwargs["timeout"] == 5
    assert ("AC cycle requested" if case == "ok" else "verify state") in output


def test_installer_check(tmp_path):
    script = Path(onecli.__file__).with_name("ins-onecli.sh")
    tool = tmp_path / "onecli"
    tool.write_text('#!/bin/bash\n[[ $1 == --version ]]\n')
    tool.chmod(0o755)
    env = dict(os.environ, PATH=str(tmp_path))
    subprocess.run([script, "--check"], env=env, check=True)
    tool.write_text("#!/bin/bash\nexit 1\n")
    assert subprocess.run([script, "--check"], env=env).returncode == 1


def test_local_install(tmp_path):
    tool = tmp_path / "onecli"
    tool.write_text('#!/bin/bash\n[[ $1 == --version ]]\n')
    tool.chmod(0o755)
    archive = tmp_path / "package.tgz"
    with tarfile.open(archive, "w:gz") as package:
        package.add(tool, arcname="onecli")
    source = Path(onecli.__file__).with_name("ins-onecli.sh").read_text()
    prefix = tmp_path / "opt"
    script = tmp_path / "install"
    source = source.replace("/opt/lenovo", str(prefix)).replace("$EUID", "0")
    source = source.replace("$(uname -sm)", '"Linux x86_64"')
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    script.write_text("\n".join("digest=" + digest if l.startswith("digest=") else l
                                for l in source.splitlines()) + "\n")
    cmd = ["/bin/bash", script, "--install", archive]
    env = dict(os.environ, PATH="/usr/bin:/bin")
    if any((Path(d) / "onecli").exists() for d in env["PATH"].split(":")):
        pytest.skip("system OneCLI takes precedence")
    valid = archive.read_bytes()
    archive.write_bytes(b"invalid")
    assert subprocess.run(cmd, env=env).returncode != 0
    assert not (prefix / "onecli").exists()
    archive.write_bytes(valid)
    subprocess.run(cmd, env=env, check=True)
    assert (prefix / "onecli/onecli").read_bytes() == tool.read_bytes()
    archive.unlink()
    subprocess.run(cmd, env=env, check=True)
