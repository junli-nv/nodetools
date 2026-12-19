from inventory_fixtures import DEFAULTS
import types

import pytest

from nodetools_runtime.commands import console
from nodetools_runtime.commands.arguments import NODE_PROGRAMS, parse_args
from nodetools_runtime.core.inventory import Host


class StubIpmi:
    def __init__(self, tool="/usr/bin/ipmitool", user="root", password="0penBmc",
                 use_env=False):
        self.tool = tool
        self.address = "10.0.0.9"
        self.user = user
        self.password = password
        self.use_env = use_env


class StubDevice:
    def __init__(self, ipmi):
        self.ipmi = ipmi
        self.closed = False

    def close(self):
        self.closed = True


class Options:
    jobs = 4
    timeout = 10.0
    cipher = 17
    reconnect = None
    reconnect_attempts = 3
    reconnect_delay = 0.0
    log_file = None
    log_dir = "logs"
    no_log = True
    console = False


def _device(ipmi=None):
    return StubDevice(ipmi or StubIpmi())


def test_close_deactivate_has_no_cipher_or_net():
    argv, env = console._deactivate_argv(_device())
    assert argv == [
        "/usr/bin/ipmitool", "-I", "lanplus", "-H", "10.0.0.9",
        "-U", "root", "-P", "0penBmc", "sol", "deactivate",
    ]
    assert "IPMI_PASSWORD" not in env


def test_open_deactivate_uses_cipher_only():
    argv, _ = console._deactivate_argv(_device(), cipher=17)
    assert argv[-4:] == ["-C", "17", "sol", "deactivate"]


def test_activate_argv_legacy_flags():
    argv, _ = console._activate_argv(_device())
    assert argv[-9:] == [
        "-C", "17", "-N", "5", "-R", "5", "sol", "activate", "usesolkeepalive",
    ]


def test_env_mode_uses_dash_e_and_environment():
    device = _device(StubIpmi(use_env=True))
    argv, env = console._activate_argv(device)
    assert "-E" in argv
    assert "-P" not in argv
    assert env["IPMI_PASSWORD"] == "0penBmc"


def test_missing_ipmitool_raises():
    device = _device(StubIpmi(tool=None))
    with pytest.raises(RuntimeError):
        console._deactivate_argv(device)


def test_close_all_prefixes_nonempty_lines(monkeypatch):
    device = _device()
    device.ipmi.address = "10.0.0.9"
    monkeypatch.setattr(console, "build_device", lambda host, options, **kwargs: device)
    captured = {}

    class Proc:
        returncode = 0
        stdout = "Info: SOL payload already deactivated\n\n"
        stderr = "extra\n"

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        return Proc()

    monkeypatch.setattr(console.subprocess, "run", fake_run)
    host = Host("cp-01", "10.0.0.9", {}, ["compute"])
    lines = []
    rc = console.close_all([host], Options(), emit=lines.append)
    assert rc == 0
    assert lines == [
        "cp-01: Info: SOL payload already deactivated",
        "cp-01: extra",
    ]
    assert device.closed is True


def test_close_all_timeout_reports_error(monkeypatch):
    device = _device()
    monkeypatch.setattr(console, "build_device", lambda host, options, **kwargs: device)

    def fake_run(argv, **kwargs):
        raise console.subprocess.TimeoutExpired(cmd="ipmitool", timeout=10)

    monkeypatch.setattr(console.subprocess, "run", fake_run)
    host = Host("cp-01", "10.0.0.9", {}, ["compute"])
    lines = []
    rc = console.close_all([host], Options(), emit=lines.append)
    assert rc == 1
    assert lines == ["cp-01: ipmitool timed out"]


def test_console_requires_terminal(monkeypatch):
    class FakeIO:
        @staticmethod
        def isatty():
            return False

        def write(self, *_):
            return 0

        def flush(self):
            pass

    monkeypatch.setattr(
        console,
        "sys",
        types.SimpleNamespace(stdin=FakeIO, stdout=FakeIO, stderr=FakeIO),
    )
    host = Host("cp-01", "10.0.0.9", {}, ["compute"])
    assert console.attach(host, Options()) == 2


def test_nodeconsole_registered_and_parsed():
    assert "nodeconsole" in NODE_PROGRAMS
    args = parse_args(["nodeconsole", "cp-01"])
    assert args.action == "open"
    assert args.console is False
    args = parse_args(["nodeconsole", "cp-01", "close", "--no-reconnect"])
    assert args.action == "close"
    assert args.reconnect is False


def test_ssh_sol_uses_bmc_address_and_inventory_overrides(monkeypatch):
    host = Host("cp-01", "192.0.2.9", {
        "sol_ssh_user": "operator", "sol_ssh_port": "2200", "sol_ssh_command": "console start",
        "ssh_host": "192.0.2.200",
    }, ["compute"])
    options = types.SimpleNamespace(user=None, timeout=12.5, debug=False)
    launched = []
    monkeypatch.setattr(console.subprocess, "run",
                        lambda argv: launched.append(argv) or types.SimpleNamespace(returncode=0))
    assert console.open_ssh(host, options) == 0
    assert launched == [["ssh", "-tt", "-o", "ConnectTimeout=13", "-p", "2200",
                         "-l", "operator", "--", "192.0.2.9", "console start"]]
    assert parse_args(["nodeconsole", "cp-01", "--ssh"]).ssh


def test_close_all_reports_nonzero_subprocess_exit(monkeypatch):
    device = _device()
    monkeypatch.setattr(console, "build_device", lambda *args, **kwargs: device)
    monkeypatch.setattr(console.subprocess, "run", lambda *args, **kwargs:
                        types.SimpleNamespace(returncode=1, stdout="", stderr="deactivation failed\n"))
    host = Host("cp-01", "192.0.2.9", {}, ["compute"])
    output = []
    assert console.close_all([host], Options(), emit=output.append) == 1
    assert output == ["cp-01: deactivation failed"]
    assert device.closed


def test_close_with_console_flag_does_not_attach(tmp_path, monkeypatch):
    from nodetools_runtime import cli

    inventory = tmp_path / "inventory.ini"
    inventory.write_text(DEFAULTS + "[compute]\ncp-01 host=192.0.2.9\n")
    calls = []
    monkeypatch.setattr(console, "close_all", lambda hosts, options: calls.extend(hosts) or 0)
    monkeypatch.setattr(console, "attach", lambda *args, **kwargs: pytest.fail("close must not attach"))
    assert cli.main(["nodeconsole", "cp-01", "close", "--console", "-i", str(inventory)]) == 0
    assert [host.name for host in calls] == ["cp-01"]


@pytest.mark.parametrize("ssh_status, expected_attempts", [(0, 1), (255, 2)])
@pytest.mark.parametrize("backend", ["ssh", "ipmitool"])
def test_console_exit_and_output_only_log(backend, ssh_status, expected_attempts, tmp_path, monkeypatch):
    import errno
    import os
    import pty
    import select
    import subprocess
    import sys
    import time
    from pathlib import Path

    detach = backend == "ipmitool" and ssh_status == 0
    fake = tmp_path / backend
    fake.write_text("#!/bin/bash\n[[ $* != *deactivate* ]] || touch $0.deactivated\nstty -echo\nprintf 'fixture login\\n'\n"
                    f"IFS= read -r input || exit 1\nprintf 'console closed\\n'\nexit {ssh_status}\n")
    fake.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    inventory = tmp_path / "inventory.ini"
    inventory.write_text(DEFAULTS + "[compute]\ncp-01 host=192.0.2.9 sol_ssh_user=operator bmc_username=root bmc_password=test\n")
    log = tmp_path / "console.jsonl"
    launcher = Path(__file__).resolve().parents[1] / "nodeconsole"
    master, slave = pty.openpty()
    try:
        with subprocess.Popen([sys.executable, str(launcher), "cp-01", *(["--ssh"] if backend == "ssh" else []), "--console",
                               "--reconnect-attempts", "2", "--reconnect-delay", "0",
                               "--log-file", str(log), "-i", str(inventory)],
                              stdin=slave, stdout=slave, stderr=slave) as proc:
            os.close(slave)
            slave = None
            output = bytearray()
            sent = 0
            try:
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    if not select.select([master], [], [], .1)[0]:
                        continue
                    try:
                        output.extend(os.read(master, 4096))
                    except OSError as exc:
                        if exc.errno != errno.EIO:
                            raise
                        break
                    if output.count(b"fixture login") > sent:
                        os.write(master, b"fixture-secret\x1d" if detach else b"fixture-secret\n")
                        sent += 1
                assert proc.wait(timeout=1) == int(ssh_status != 0), output
                assert output.count(b"fixture login") == expected_attempts
                assert (b"reconnect attempts exhausted" in output) == (ssh_status != 0)
                if not detach:
                    assert b"console closed" in output
            finally:
                if proc.poll() is None:
                    proc.kill()
    finally:
        os.close(master)
        if slave is not None:
            os.close(slave)
    assert "fixture-secret" not in log.read_text()
    assert not fake.with_suffix(".deactivated").exists()


def test_xe9780_ssh_console(monkeypatch):
    import os
    from unittest.mock import Mock

    host = Host("x", "192.0.2.9", {"bmc_username": "root", "bmc_password": "fixture-secret"}, ["compute"])
    opts = types.SimpleNamespace(user=None, timeout=10, debug=False)
    monkeypatch.setattr(console, "build_device", Mock(side_effect=AssertionError("unexpected discovery")))
    plain = console.ssh_argv(host, opts)
    assert console._ssh_session(host, opts, interactive=True) == (plain, None)
    host.vars["sol_ssh_profile"] = "other"
    assert console._ssh_session(host, opts, interactive=True) == (plain, None)
    host.vars["sol_ssh_profile"] = "dell-xe9780"
    assert console.ssh_argv(host, opts) == plain
    monkeypatch.setattr(console.shutil, "which", lambda name: "/usr/bin/sshpass")
    argv, password = console._ssh_session(host, opts, interactive=True)
    assert argv[-1] == "console com2"
    wrapped = console._password_argv(argv, password)
    assert "fixture-secret" not in str(wrapped)
    with os.fdopen(int(wrapped[2]), "rb") as pipe:
        assert pipe.read() == b"fixture-secret\n"
    for key, value in (("sol_ssh_host", "192.0.2.8"), ("sol_ssh_port", "2222"),
                       ("sol_ssh_command", "custom"), ("sol_ssh_user", "other")):
        host.vars[key] = value
        assert console._ssh_session(host, opts, interactive=True)[1] is None
        del host.vars[key]
    del host.vars["bmc_password"]
    assert console._ssh_session(host, opts, interactive=True) == (console.ssh_argv(host, opts), None)
