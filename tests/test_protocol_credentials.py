from types import SimpleNamespace

import pytest

from nodetools_runtime.commands import context
from nodetools_runtime import cli
from nodetools_runtime.commands import console
from nodetools_runtime.core import runtime
from nodetools_runtime.commands.arguments import parse_args
from nodetools_runtime.core.inventory import Inventory
from nodetools_runtime.transport.ipmi import Ipmi
from nodetools_runtime.transport.redfish import Redfish


def inventory(extra):
    return Inventory.from_text(
        "[compute]\nHGX001 host=192.0.2.1\n[compute:vars]\noem=smc\nplatform=hgx\n"
        "bmc_username=rf-user\nbmc_password=rf-pass\n" + extra)


@pytest.mark.parametrize("extra", ["", "ipmi_bmc_username=u\n", "ipmi_bmc_password=p\n"])
def test_partial_credentials_rejected(extra):
    from nodetools_runtime.core.inventory import InventoryError
    with pytest.raises(InventoryError, match="missing"):
        inventory(extra)


@pytest.mark.parametrize("overrides,rf,ipmi", [
    ([], ("rf-user", "rf-pass"), ("ipmi-user", "ipmi-pass")),
    (["--user", "override"], ("override", "rf-pass"), ("override", "ipmi-pass")),
    (["--password", ""], ("rf-user", ""), ("ipmi-user", "")),
    (["--user", "override", "--password", "override-pass"],
     ("override", "override-pass"), ("override", "override-pass")),
])
def test_build_device_routes_credentials_and_sol(overrides, rf, ipmi):
    inv = inventory("ipmi_bmc_username=ipmi-user\nipmi_bmc_password=ipmi-pass\n")
    args = parse_args(["nodepower", "HGX001", *overrides])
    options = context.Options(args)
    context._apply_defaults(options, inv, args)
    seen = {}
    def redfish_factory(address, user, password, **kwargs):
        seen["redfish"] = (user, password)
        return SimpleNamespace(close=lambda: None, set_deadline=lambda d: None)
    device = runtime.build_device(
        inv.get("HGX001"), options, load_profile=False,
        redfish_factory=redfish_factory,
        ipmi_factory=lambda *a, **kw: Ipmi(*a, **kw, tool="ipmitool"))
    try:
        assert seen["redfish"] == rf
        assert (device.ipmi.user, device.ipmi.password) == ipmi
        argv, _ = console._activate_argv(device)
        assert argv[argv.index("-U") + 1] == ipmi[0]
        assert argv[argv.index("-P") + 1] == ipmi[1]
    finally:
        device.close()


@pytest.mark.parametrize("command,action,backend", [
    ("nodepower", "status", []),
    ("nodepower", "status", ["--backend", "ipmi"]),
    ("nodeboot", "disk", []),
])
@pytest.mark.parametrize("filename", ["inventory.ini", "inventory.txt"])
def test_cli_uses_independent_ipmi_credentials(command, action, backend, filename,
                                               tmp_path, monkeypatch, capsys):
    path = tmp_path / filename
    path.write_text(
        "[compute]\nHGX001 host=192.0.2.1\n"
        "HGX002 host=192.0.2.2 ipmi_bmc_username=host-user ipmi_bmc_password=host-pass\n"
        "[SMC]\nHGX[001-002]\n[SMC:vars]\noem=smc\nplatform=hgx\n"
        "bmc_username=rf-user\nbmc_password=rf-pass\n"
        "ipmi_bmc_username=ipmi-user\nipmi_bmc_password=ipmi-pass\n")
    requests = {}
    def run(self, argv):
        requests.setdefault(self.address, []).append((self.user, self.password, argv))
        if argv[1] == "bootparam":
            return "Boot parameter data: 8008000000"
        return "Chassis Power is on" if command == "nodepower" else "Set Boot Device to disk"
    def no_redfish(*args, **kwargs):
        pytest.fail("IPMI operation must not probe Redfish")
    monkeypatch.setattr(Ipmi, "_run", run)
    monkeypatch.setattr(Redfish, "get", no_redfish)
    assert cli.main([command, "HGX[001-002]", action, "-i", str(path), *backend]) == 0
    expected = [["power", "status"]] if command == "nodepower" else [
        ["chassis", "bootdev", "disk"], ["chassis", "bootparam", "get", "5"]]
    assert requests == {
        "192.0.2.1": [("ipmi-user", "ipmi-pass", cmd) for cmd in expected],
        "192.0.2.2": [("host-user", "host-pass", cmd) for cmd in expected],
    }
    output = capsys.readouterr().out
    assert "HGX001:" in output and "HGX002:" in output
