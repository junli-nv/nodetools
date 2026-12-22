from inventory_fixtures import DEFAULTS
import shlex
import subprocess

import pytest

from nodetools_runtime import cli
from nodetools_runtime.commands import completion


@pytest.mark.parametrize("words,expected", [
    (["./nodetools", "inv"], {"inventory"}),
    (["nodetools", "inventory", "im"], {"import"}),
    (["./nodepower", "HGX001", "st"], {"status"}),
    (["nodetools", "nodepower", "HGX001", "--back"], {"--backend"}),
    (["nodepower", "HGX001", "--backend", "r"], {"redfish"}),
    (["nodetools", "nodefw", "HGX001", "up"], {"update"}),
    (["nodebmc", "HGX001", "ti"], {"time"}),
    (["nodetools", "nodeos", "HGX001", "bmc", "add"], {"adduser"}),
    (["nodetools", "completion", "in"], {"install"}),
])
def test_completion_matches_live_cli(words, expected):
    assert expected <= set(completion.candidates(words, len(words)-1))


def test_nodes_groups_and_no_credentials_or_device_requests(tmp_path, monkeypatch):
    import requests
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NODETOOLS_INVENTORY", str(tmp_path / "inventory.ini"))
    (tmp_path / "inventory.ini").write_text(
        DEFAULTS + "[compute]\nHGX001 host=192.0.2.1\nHGX002 host=192.0.2.2\n"
        "[compute:vars]\nbmc_password=NeverShowThisSecret\n")
    def forbidden(*args, **kwargs):
        raise AssertionError("completion must not query a device")
    monkeypatch.setattr(requests.sessions.Session, "request", forbidden)
    assert completion.candidates(["./nodepower", "HG"], 1) == ["HGX001", "HGX002"]
    assert "compute" in completion.candidates(["nodepower", "co"], 1)
    assert completion.candidates(["nodepower", "HGX001", "--password", ""], 3) == []
    assert completion.candidates(["nodetools", "inventory", "import", ""], 3) == []


def test_generated_bash_runs_actual_completion(tmp_path):
    script = tmp_path / "completion with spaces.bash"
    script.write_text(completion.bash_script())
    assert subprocess.run(["/bin/bash", "-n", str(script)]).returncode == 0
    command = (
        "source " + shlex.quote(str(script)) + "\n"
        "COMP_WORDS=(./nodetools inv)\nCOMP_CWORD=1\n"
        "_nodetools_complete\nprintf '%s\\n' \"${COMPREPLY[@]}\"\n"
        "complete -p ./nodepower\n")
    result = subprocess.run(["/bin/bash", "-c", command],
                            text=True, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[0] == "inventory"
    assert "-F _nodetools_complete ./nodepower" in result.stdout


def test_install_preserves_profile_and_is_idempotent(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    profile = tmp_path / ".profile"
    profile.write_text("# existing config\nexport MY_SETTING=kept\n")
    for _ in range(2):
        assert cli.main(["completion", "install"]) == 0
    text = profile.read_text()
    assert text.startswith("# existing config\nexport MY_SETTING=kept\n")
    assert text.count("# nodetools Bash completion") == 1
    script = tmp_path / ".local/share/nodetools/completion.bash"
    assert script.exists()
    assert "source " in capsys.readouterr().out


def test_removed_inventory_entries_and_flags_are_not_completed():
    assert completion.candidates(["nodetools", "inventory", ""], 2) == ["import", "platforms", "show"]
    flags = completion.candidates(["nodetools", "inventory", "import", "-"], 3)
    assert not {"-i", "--inventory", "--apply", "--from"} & set(flags)
