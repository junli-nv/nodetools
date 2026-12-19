from inventory_fixtures import DEFAULTS
import pytest

from nodetools_runtime.commands.arguments import NODE_PROGRAMS, parse_args


def test_nvswitch_fan_command_is_not_registered():
    assert "nvswfan" not in NODE_PROGRAMS
    with pytest.raises(SystemExit) as exc:
        parse_args(["nvswfan"])
    assert exc.value.code == 2

    from nodetools_runtime.audit.read_audit import cases_for

    assert all(case["cap"] != "fan" for case in cases_for("nvswitch"))
    for role in ("compute", "powershelf"):
        assert any(case["cap"] == "fan" for case in cases_for(role))


def test_command_help_focuses_on_actions(capsys):
    texts = {}
    for command in (*NODE_PROGRAMS, "scan", "inventory"):
        with pytest.raises(SystemExit) as exc:
            parse_args([command, "--help"])
        assert exc.value.code == 0
        texts[command] = capsys.readouterr().out
        for flag in ("--jobs", "--password", "--no-cache"):
            assert flag not in texts[command]

    assert "--timeout" in texts["nodefan"]
    assert "--node-timeout" in texts["nodefan"]
    assert "may also restart immediately" in texts["nodebios"]
    assert "Write the nodetools OEM preset" in texts["nodebios"]
    assert "fixed 50% PWM" in texts["nodefan"]
    assert "fixed 80% PWM" in texts["nodefan"]
    assert "Netweb" not in texts["psfan"]
    assert "Power the tray off and back on" in texts["nvswpower"]
    assert "  reset " not in texts["nvswpower"]
    assert "  reseat " not in texts["nvswpower"]
    assert "Read HMC logs" in texts["nodeeventlog"]
    assert "Read BMC logs" in texts["nvsweventlog"]
    assert "Read BMC logs" not in texts["pseventlog"]
    assert "Read the default logs" in texts["pseventlog"]
    for command in ("nvsweventlog", "pseventlog"):
        assert "hmc" not in texts[command].lower()


@pytest.mark.parametrize("command", ["nvsweventlog", "pseventlog"])
@pytest.mark.parametrize("action", [["hmc"], ["--action", "HMC"]])
def test_infrastructure_eventlog_rejects_hmc_before_inventory(command, action, capsys):
    from nodetools_runtime import cli

    assert cli.main([command, "-i", "/nonexistent-inventory", "device-01", *action]) == 1
    assert "only available for compute trays" in capsys.readouterr().err


def test_full_help_available_on_all_commands(capsys):
    commands = [[], *([name] for name in (*NODE_PROGRAMS, "scan", "inventory", "list", "ping")),
                ["inventory", "show"]]
    for command in commands:
        with pytest.raises(SystemExit) as exc:
            parse_args([*command, "--help-full"])
        assert exc.value.code == 0, command
        output = capsys.readouterr().out
        assert "usage:" in output, command
        if command == ["nodefan"]:
            for flag in ("--jobs JOBS", "--node-timeout", "--inventory", "--password", "--no-cache"):
                assert flag in output


def test_hidden_common_options_still_parse():
    args = parse_args(["nodefan", "HGX474", "check", "--jobs", "4", "--node-timeout", "8"])
    assert (args.noderange, args.action, args.jobs, args.node_timeout) == ("HGX474", "check", 4, 8)


@pytest.mark.parametrize("flag", ["-x", "--debug"])
def test_debug_flag_is_available_on_all_commands(flag):
    for command in (*NODE_PROGRAMS, "scan", "list", "ping"):
        assert parse_args([command, flag]).debug is True, command
    for action in ("show",):
        assert parse_args(["inventory", action, flag]).debug is True
        assert parse_args(["inventory", flag, action]).debug is True
        assert parse_args([flag, "inventory", action]).debug is True


def test_scan_accepts_three_roles_and_reports_cache_paths(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace

    from nodetools_runtime import cli
    from nodetools_runtime.core import runtime, scan

    inventory = tmp_path / "inventory.ini"
    inventory.write_text(
        DEFAULTS + "[compute]\ncp01 ansible_host=192.0.2.1\n"
        "[nvswitch:vars]\nplatform=nvl\ngpu=gb300\noem=smc\nrole=nvswitch\n[nvswitch]\nnvl01 ansible_host=192.0.2.2\n"
        "[powershelf:vars]\nplatform=nvl\ngpu=gb300\noem=smc\nrole=powershelf\n[powershelf]\npwr01 ansible_host=192.0.2.3\n"
    )
    cache = tmp_path / "scan cache"
    monkeypatch.setattr(scan, "SCAN_CACHE_DIR", str(cache))
    selected = []

    def build_device(host, options, **kwargs):
        selected.append((host.name, host.role))
        assert (options.timeout, options.node_timeout) == (5, 45)
        assert kwargs.get("apply_deadline", True)
        return SimpleNamespace(role=host.role, redfish=SimpleNamespace(), close=lambda: None)

    def probe(device, workers):
        return {
            "key": device.role if device.role != "powershelf" else None,
            "chassis": [],
            "caps": {},
            "platform": "nvl",
            "odm": "test",
            "generation": "gb300",
        }

    monkeypatch.setattr(runtime, "build_device", build_device)
    monkeypatch.setattr(scan, "probe", probe)
    assert cli.main(["scan", "-i", str(inventory), "cp01", "nvl01", "pwr01", "--timeout", "5", "--node-timeout", "45"]) == 0
    selected.sort()
    assert selected == [("cp01", "compute"), ("nvl01", "nvswitch"), ("pwr01", "powershelf")]
    output = capsys.readouterr().out
    for name, role in selected[:2]:
        path = cache / (role + ".json")
        assert path.is_file()
        assert "{}: cache saved to {}".format(name, path) in output
    assert "pwr01: cache not written (device identity unavailable)" in output


def test_scan_rejects_removed_one_per_type_option():
    with pytest.raises(SystemExit) as exc:
        parse_args(["scan", "--one-per-type", "cp01"])
    assert exc.value.code == 2


def test_inventory_import_uses_only_positional_files(capsys):
    args = parse_args(["inventory", "import", "--oem", "smc", "--platform", "nvl", "--gpu", "gb300", "/tmp/hosts.list", "/tmp/passwd.sh"])
    assert args.source == "/tmp/hosts.list"
    assert args.passwd_file == "/tmp/passwd.sh"
    assert args.output == "inventory.ini"
    assert parse_args(["inventory", "import", "--oem", "smc", "--platform", "nvl", "--gpu", "gb300", "hosts.list", "passwd.sh", "lab.ini"]).output == "lab.ini"
    for extra in (["-i", "lab.ini"], ["--apply"], ["--from", "hosts.list"]):
        with pytest.raises(SystemExit) as exc:
            parse_args(["inventory", "import", "--oem", "smc", "--platform", "nvl", "--gpu", "gb300", "hosts.list", "passwd.sh", *extra])
        assert exc.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err


def test_inventory_has_one_import_entry_and_no_init_alias():
    import argparse
    from nodetools_runtime.commands.arguments import build_parser
    root = build_parser()
    commands = next(a.choices for a in root._actions
                    if isinstance(a, argparse._SubParsersAction))
    inventory = commands["inventory"]
    entries = next(a.choices for a in inventory._actions
                   if isinstance(a, argparse._SubParsersAction))
    assert set(entries) == {"import", "platforms", "show"}
    with pytest.raises(SystemExit) as exc:
        parse_args(["inventory", "init"])
    assert exc.value.code == 2


@pytest.mark.parametrize("command,flags", [
    ("nodefan", ("--fan-profiles",)),
    ("nodemon", ("--psu-voltage", "--psu-power-factor")),
    ("nodeconsole", ("--log-file", "--log-dir", "--no-log")),
])
def test_technical_settings_are_in_full_help(command, flags, capsys):
    with pytest.raises(SystemExit):
        parse_args([command, "--help"])
    short = capsys.readouterr().out
    with pytest.raises(SystemExit):
        parse_args([command, "--help-full"])
    full = capsys.readouterr().out
    for flag in flags:
        assert flag not in short
        assert flag in full


@pytest.mark.parametrize("flags", [[], ["--oem", "smc"], ["--platform", "nvl", "--gpu", "gb200"]])
def test_import_requires_batch_identity(flags):
    with pytest.raises(SystemExit) as exc:
        parse_args(["inventory", "import", "hosts.list", "passwd.sh", *flags])
    assert exc.value.code == 2
