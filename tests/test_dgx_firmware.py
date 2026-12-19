from types import SimpleNamespace
from unittest.mock import Mock
import subprocess

import pytest

from nodetools_runtime.commands import firmware_cli
from nodetools_runtime.errors import CapUnsupported, NodetoolsError, TransportError
from nodetools_runtime.oem.vendors.nvidia.hgx import firmware as dgx


def setup(tmp_path, monkeypatch):
    package = tmp_path / "vendor firmware.fwpkg"
    package.write_bytes(b"offline package")
    config = tmp_path / "component.json"
    config.write_text('{"Targets": ["GPU_TRAY"]}')
    path = "/redfish/v1/Systems/DGX"
    resources = {
        "/redfish/v1/Systems": {"Members": [{"@odata.id": path}]},
        path: {"Model": "DGX B200", "Manufacturer": "NVIDIA", "Id": "DGX"},
    }
    credentials = {"bmc_username": "test", "bmc_password": "test-secret"}
    device = SimpleNamespace(name="offline", role="compute", address="192.0.2.1",
                             vars={"oem": "nvidia", "platform": "hgx"},
                             redfish=SimpleNamespace(get=resources.get),
                             cred=credentials.get, options=SimpleNamespace(debug=True))
    monkeypatch.setattr(dgx.shutil, "which", lambda name: "/vendor/nvfwupd")
    run = Mock(return_value=SimpleNamespace(returncode=0, stdout="", stderr=""))
    monkeypatch.setattr(dgx.subprocess, "run", run)
    args = SimpleNamespace(action="check", component="hgx", package=package, config=config, reflash=False)
    return device, args, run, resources


def test_dgx_check_and_update_arguments(tmp_path, monkeypatch, capsys):
    device, args, run, _ = setup(tmp_path, monkeypatch)
    assert "preflight passed" in firmware_cli.run(device, args)[0]
    run.assert_not_called()
    args.action = "update"
    assert "nvfwupd completed" in firmware_cli.run(device, args)[0]
    argv = run.call_args.args[0]
    assert argv == ["/vendor/nvfwupd", "-v", "-t", "ip=192.0.2.1", "user=test",
                    "password=test-secret", "update_fw", "-p", str(args.package.resolve()),
                    "-y", "-s", str(args.config.resolve())]
    assert run.call_count == 1
    assert "test-secret" not in capsys.readouterr().err


@pytest.mark.parametrize("failure", ("exit", "timeout"))
def test_dgx_failure_is_not_retried(tmp_path, monkeypatch, failure):
    device, args, run, _ = setup(tmp_path, monkeypatch)
    args.action = "update"
    if failure == "exit":
        run.return_value.returncode = 1
    else:
        run.side_effect = subprocess.TimeoutExpired("nvfwupd", 1)
    with pytest.raises(TransportError, match="inspect the update state"):
        firmware_cli.run(device, args)
    assert run.call_count == 1


def test_dgx_requires_explicit_component_configuration(tmp_path, monkeypatch):
    device, args, run, _ = setup(tmp_path, monkeypatch)
    args.config = None
    with pytest.raises(NodetoolsError, match="requires --config"):
        firmware_cli.run(device, args)
    run.assert_not_called()


def test_dgx_wrong_platform_cannot_use_update_adapter(tmp_path, monkeypatch):
    device, args, run, _ = setup(tmp_path, monkeypatch)
    device.vars["platform"] = "nvl"
    with pytest.raises(NodetoolsError, match="host system"):
        firmware_cli.run(device, args)
    run.assert_not_called()


def test_dgx_unknown_model_has_no_fallback(tmp_path, monkeypatch):
    device, args, run, resources = setup(tmp_path, monkeypatch)
    resources["/redfish/v1/Systems/DGX"]["Model"] = "Unrelated system"
    with pytest.raises(CapUnsupported, match="no update adapter"):
        firmware_cli.run(device, args)
    run.assert_not_called()
