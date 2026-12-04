from types import SimpleNamespace

import pytest

from nodetools_runtime import cli, console, runtime
from nodetools_runtime.arguments import parse_args
from nodetools_runtime.inventory import Inventory
from nodetools_runtime.inventory_credentials import with_credentials
from nodetools_runtime.transport.ipmi import Ipmi
from nodetools_runtime.transport.redfish import Redfish


def inventory(extra="", inline="", group=""):
    return Inventory.from_text(
        "[compute]\nHGX001 host=192.0.2.1 " + inline + "\n"
        "HGX002 host=192.0.2.2\n"
        "[compute:vars]\nbmc_username=rf-user\nbmc_password=rf-pass\n"
        + extra + group
    )


@pytest.mark.parametrize("extra,expected", [
    ("", ("rf-user", "rf-pass")),
    ("ipmi_bmc_username=ipmi-user\n", ("ipmi-user", "rf-pass")),
    ("ipmi_bmc_password=ipmi-pass\n", ("rf-user", "ipmi-pass")),
    ("ipmi_bmc_username=ipmi-user\nipmi_bmc_password=ipmi-pass\n",
     ("ipmi-user", "ipmi-pass")),
    ("ipmi_bmc_username=\nipmi_bmc_password=\n", ("", "")),
])
def test_protocol_credentials_and_missing_field_fallback(extra, expected):
    host = inventory(extra).get("HGX001")
    options = SimpleNamespace(user=None, password=None)
    assert runtime._resolve_creds(host, options) == ("rf-user", "rf-pass")
    assert runtime._resolve_creds(host, options, "ipmi") == expected


@pytest.mark.parametrize("group_key,host_key", [
    ("bmc_user", "bmc_username"), ("bmc_username", "bmc_user"),
])
def test_username_aliases_preserve_layer_precedence(group_key, host_key):
    host = Inventory.from_text(
        "[all:vars]\nbmc_username=global\n[compute]\n"
        f"HGX001 host=192.0.2.1 {host_key}=inline\n"
        f"[compute:vars]\n{group_key}=group\n"
    ).get("HGX001")
    assert runtime._resolve_creds(host, SimpleNamespace(user=None, password=None))[0] == "inline"


@pytest.mark.parametrize("role,prefix", [
    ("nvswitch", "nvswitch"), ("powershelf", "powershelf"),
])
def test_role_credentials_are_not_replaced_by_compute_ipmi(role, prefix):
    host = Inventory.from_text(
        f"[{role}]\ndevice host=192.0.2.3\n[{role}:vars]\n"
        f"{prefix}_bmc_user=role-user\n{prefix}_bmc_password=role-pass\n"
        "ipmi_bmc_username=compute-ipmi\nipmi_bmc_password=compute-pass\n"
    ).get("device")
    options = SimpleNamespace(user=None, password=None)
    for protocol in ("redfish", "ipmi"):
        assert runtime._resolve_creds(host, options, protocol) == ("role-user", "role-pass")


@pytest.mark.parametrize("reference", [False, True])
def test_import_preserves_both_protocols(tmp_path, reference):
    path = tmp_path / "passwd.sh"
    path.write_text(
        "export bmc_username=rf-user\nexport bmc_password=rf-pass\n"
        + ("export ipmi_bmc_username=${bmc_username}\nexport ipmi_bmc_password=${bmc_password}\n"
           if reference else
           "export ipmi_bmc_username=ipmi-user\nexport ipmi_bmc_password=ipmi-pass\n")
    )
    host = Inventory.from_text(with_credentials(
        "[compute]\nHGX001 host=192.0.2.1\n", path)).get("HGX001")
    options = SimpleNamespace(user=None, password=None)
    assert runtime._resolve_creds(host, options) == ("rf-user", "rf-pass")
    assert runtime._resolve_creds(host, options, "ipmi") == (
        ("rf-user", "rf-pass") if reference else ("ipmi-user", "ipmi-pass"))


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
    options = cli.Options(args)
    cli._apply_defaults(options, inv, args)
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
        "[SMC]\nHGX[001-002]\n[SMC:vars]\noem=smc\n"
        "bmc_username=rf-user\nbmc_password=rf-pass\n"
        "ipmi_bmc_username=ipmi-user\nipmi_bmc_password=ipmi-pass\n")
    requests = {}
    def run(self, argv):
        requests[self.address] = (self.user, self.password, argv)
        return "Chassis Power is on" if command == "nodepower" else "Set Boot Device to disk"
    def no_redfish(*args, **kwargs):
        pytest.fail("IPMI operation must not probe Redfish")
    monkeypatch.setattr(Ipmi, "_run", run)
    monkeypatch.setattr(Redfish, "get", no_redfish)
    assert cli.main([command, "HGX[001-002]", action, "-i", str(path), *backend]) == 0
    expected = ["power", "status"] if command == "nodepower" else ["chassis", "bootdev", "disk"]
    assert requests == {
        "192.0.2.1": ("ipmi-user", "ipmi-pass", expected),
        "192.0.2.2": ("host-user", "host-pass", expected),
    }
    output = capsys.readouterr().out
    assert "HGX001:" in output and "HGX002:" in output


def test_ipmi_only_import_does_not_populate_redfish_credentials(tmp_path):
    path = tmp_path / "passwd.sh"
    path.write_text("ipmi_bmc_username=ipmi-only\nipmi_bmc_password=ipmi-secret\n")
    host = Inventory.from_text(with_credentials(
        "[compute]\nHGX001 host=192.0.2.1\n", path)).get("HGX001")
    options = SimpleNamespace(user=None, password=None)
    assert runtime._resolve_creds(host, options) == (None, None)
    assert runtime._resolve_creds(host, options, "ipmi") == ("ipmi-only", "ipmi-secret")
