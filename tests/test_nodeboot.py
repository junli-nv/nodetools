from inventory_fixtures import DEFAULTS
from types import SimpleNamespace

import pytest

from nodetools_runtime.core import model
from nodetools_runtime import oem
from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.core.inventory import Host
from nodetools_runtime.subjects import boot

SYSTEM = "/redfish/v1/Systems/Tray1"


def make_device(*, ipmi_output=None, system_id=None, ambiguous=False, modes=None, patch_status=204):
    vars_ = {"system_id": system_id} if system_id is not None else {}
    device = model.Device(Host("tray-01", variables=vars_, groups=["compute"]))
    calls = []

    def run(*args):
        calls.append(("ipmi", args))
        if ipmi_output is None:
            raise TransportError("IPMI timeout")
        return ipmi_output

    def get(path):
        calls.append(("get", path))
        if path == boot.SYSTEMS:
            members = [{"@odata.id": SYSTEM}]
            if ambiguous:
                members.append({"@odata.id": boot.SYSTEMS + "/Tray2"})
            return {"Members": members}
        if path == SYSTEM:
            return {"Boot": {
                "BootSourceOverrideTarget@Redfish.AllowableValues": ["Pxe", "Hdd", "BiosSetup", "Cd"],
                "BootSourceOverrideEnabled@Redfish.AllowableValues": modes,
                "BootOrder": ["Boot0001", "Boot0002"],
            }}
        return None

    def patch(path, body, etag_source=None):
        calls.append(("patch", path, body, etag_source))
        return patch_status, {}

    device.ipmi = SimpleNamespace(run=run)
    device.redfish = SimpleNamespace(get=get, patch=patch)
    device.odm = oem.get("unknown")
    return device, calls


@pytest.mark.parametrize(("action", "target"), [
    ("pxe", "Pxe"), ("disk", "Hdd"), ("bios", "BiosSetup"), ("cdrom", "Cd"),
])
def test_ipmi_failure_uses_only_a_redfish_once_override(action, target):
    device, calls = make_device()
    assert "Redfish fallback: " + target in boot.collect(device, action, None)[0]
    assert calls == [
        ("ipmi", ("chassis", "bootdev", action)),
        ("get", boot.SYSTEMS),
        ("get", SYSTEM),
        ("patch", SYSTEM, {"Boot": {
            "BootSourceOverrideEnabled": "Once", "BootSourceOverrideTarget": target,
        }}, SYSTEM),
    ]


def test_ipmi_success_never_uses_redfish():
    device, calls = make_device(ipmi_output="Boot parameter data: 8004000000")
    assert "via IPMI" in boot.collect(device, "pxe", None)[0]
    assert calls == [("ipmi", ("chassis", "bootdev", "pxe")),
                     ("ipmi", ("chassis", "bootparam", "get", "5"))]


def test_scoped_system_skips_unscoped_ipmi():
    device, calls = make_device(system_id="Tray1", ambiguous=True)
    assert "via Redfish: Pxe" in boot.collect(device, "pxe", None)[0]
    assert [call[0] for call in calls] == ["get", "patch"]


@pytest.mark.parametrize(("params", "reason"), [
    ({"ambiguous": True}, "configure system_id"),
    ({"modes": ["Continuous"]}, "does not advertise the Once"),
    ({"patch_status": 400}, "HTTP 400"),
])
def test_redfish_failure_reports_both_errors(params, reason):
    device, calls = make_device(**params)
    with pytest.raises(TransportError, match=r"IPMI bootdev failed.*IPMI timeout.*Redfish fallback failed.*" + reason):
        boot.collect(device, "pxe", None)
    if "patch_status" not in params:
        assert all(call[0] != "patch" for call in calls)


def test_invalid_action_rejected_before_any_request():
    device, calls = make_device()
    with pytest.raises(CapUnsupported, match="unsupported boot device"):
        boot.collect(device, "off", None)
    assert calls == []


@pytest.mark.parametrize("command,action", [("nodepower", "status"), ("nodeboot", "disk")])
def test_cli_defaults_to_ipmi_without_redfish_probe(command, action, tmp_path, monkeypatch, capsys):
    from nodetools_runtime import cli
    from nodetools_runtime.transport.ipmi import Ipmi
    from nodetools_runtime.transport.redfish import Redfish

    path = tmp_path / "inventory.ini"
    path.write_text(DEFAULTS + "[compute]\nnode1 host=192.0.2.1\n")
    requests = []

    def ipmi_run(self, argv):
        requests.append(argv)
        if argv[1] == "bootparam":
            return "Boot parameter data: 8008000000"
        return "Chassis Power is on" if command == "nodepower" else "Set Boot Device to disk"

    def unexpected_redfish(*args, **kwargs):
        pytest.fail("IPMI backend touched Redfish")

    monkeypatch.setattr(Ipmi, "_run", ipmi_run)
    monkeypatch.setattr(Redfish, "get", unexpected_redfish)
    assert cli.main([command, "node1", action, "-i", str(path)]) == 0
    assert requests == ([["power", "status"]] if command == "nodepower" else [
        ["chassis", "bootdev", "disk"], ["chassis", "bootparam", "get", "5"]])
    assert capsys.readouterr().out.startswith("node1: ")


def test_explicit_redfish_boot_does_not_try_ipmi():
    device, calls = make_device(system_id="Tray1")
    result = boot.collect(device, "bios", SimpleNamespace(backend="redfish"))
    assert "via Redfish: BiosSetup" in result[0]
    assert [call[0] for call in calls] == ["get", "patch"]


def test_explicit_ipmi_boot_requires_an_unambiguous_bmc_scope():
    device, calls = make_device(system_id="Tray1")
    with pytest.raises(CapUnsupported, match="specific system"):
        boot.collect(device, "disk", SimpleNamespace(backend="ipmi"))
    assert calls == []


def test_explicit_redfish_power_uses_advertised_action():
    from nodetools_runtime.subjects import power

    device, _ = make_device(system_id="Tray1")
    target = SYSTEM + "/Actions/ComputerSystem.Reset"
    device.redfish = SimpleNamespace(
        get=lambda path: {"PowerState": "Off", "Actions": {"#ComputerSystem.Reset": {
            "target": target, "ResetType@Redfish.AllowableValues": ["On"]}}},
        post=lambda path, data: (204, {}) if (path, data) == (target, {"ResetType": "On"}) else (400, {}),
    )
    options = SimpleNamespace(backend="redfish")
    assert power.collect(device, "status", options) == ["tray-01: Off"]
    assert "Accepted On via Redfish" in power.collect(device, "on", options)[0]
    with pytest.raises(CapUnsupported, match="did not advertise reset type"):
        power.collect(device, "off", options)


@pytest.mark.parametrize("aux_power", [None, "Off"])
def test_explicit_redfish_power_status_identifies_unique_host(aux_power, tmp_path, monkeypatch, capsys):
    from nodetools_runtime import cli
    from nodetools_runtime.transport.redfish import Redfish

    inventory = tmp_path / "inventory.ini"
    inventory.write_text(DEFAULTS + "[compute]\nnode1 host=192.0.2.1\n")
    calls = []
    host_path = "/redfish/v1/Systems/1"
    auxiliary = "/redfish/v1/Systems/NV"
    resources = {
        "/redfish/v1/Systems": {"Members": [{"@odata.id": auxiliary}, {"@odata.id": host_path}]},
        host_path: {"SystemType": "Physical", "PowerState": "On"},
        auxiliary: {"SystemType": "Physical"},
    }
    if aux_power is not None:
        resources[auxiliary]["PowerState"] = aux_power

    def get(self, path, **kwargs):
        calls.append(path)
        return resources[path]

    monkeypatch.setattr(Redfish, "get", get)
    args = ["nodepower", "node1", "--backend", "redfish", "-i", str(inventory)]
    assert cli.main(args) == (0 if aux_power is None else 1)
    assert calls == ["/redfish/v1/Systems", auxiliary, host_path]
    output = capsys.readouterr().out
    if aux_power is None:
        assert output == "node1: On\n"
    else:
        assert "configure system_id" in output

    calls.clear()
    assert cli.main([*args[:2], "off", *args[2:]]) == 1
    assert calls == ["/redfish/v1/Systems"]
    assert "configure system_id" in capsys.readouterr().out


def test_redfish_power_batch_preserves_results_across_layouts_and_timeout(tmp_path, monkeypatch, capsys):
    from nodetools_runtime import cli
    from nodetools_runtime.transport.redfish import Redfish

    inventory = tmp_path / "inventory.ini"
    inventory.write_text(
        DEFAULTS + "[compute]\n"
        "node1 host=192.0.2.1\n"
        "node2 host=192.0.2.2\n"
        "node3 host=192.0.2.3 system_id=Tray1\n"
        "node4 host=192.0.2.4\n"
    )
    host = boot.SYSTEMS + "/1"
    aux = boot.SYSTEMS + "/NV"
    requests = {f"192.0.2.{i}": [] for i in range(1, 5)}

    def get(self, path, **kwargs):
        requests[self.address].append(path)
        if path == boot.SYSTEMS:
            members = [aux, host] if self.address == "192.0.2.1" else [host]
            return {"Members": [{"@odata.id": member} for member in members]}
        if path == aux:
            return {"SystemType": "Physical"}
        if self.address == "192.0.2.2":
            raise TransportError("Redfish GET timed out " + path)
        return {"SystemType": "Physical", "PowerState": "Off" if path == SYSTEM else "On"}

    monkeypatch.setattr(Redfish, "get", get)
    assert cli.main([
        "nodepower", "node[1-4]", "--backend", "redfish", "--jobs", "4", "-i", str(inventory),
    ]) == 1
    result = capsys.readouterr()
    assert set(result.out.splitlines()) == {"node1: On", "node2: NA", "node3: Off", "node4: On"}
    assert "node2: TransportError: Redfish GET timed out " + host in result.err
    assert requests == {
        "192.0.2.1": [boot.SYSTEMS, aux, host],
        "192.0.2.2": [boot.SYSTEMS, host],
        "192.0.2.3": [SYSTEM],
        "192.0.2.4": [boot.SYSTEMS, host],
    }


def test_explicit_redfish_boot_rejects_ambiguous_systems_before_writing():
    device, calls = make_device(ambiguous=True)
    with pytest.raises(CapUnsupported, match="configure system_id"):
        boot.collect(device, "disk", SimpleNamespace(backend="redfish"))
    assert calls == [("get", boot.SYSTEMS)]


@pytest.mark.parametrize("flags", ["a018000000", "8018000000", "e018000000", "a004000000", "2018000000", "c018000000", "8004000000"])
def test_cli_supermicro_b300_bios_checks_once_setup_flags(flags, tmp_path, monkeypatch, capsys):
    from nodetools_runtime import cli
    from nodetools_runtime.transport.ipmi import Ipmi
    from nodetools_runtime.transport.redfish import Redfish

    path = tmp_path / "inventory.ini"
    path.write_text(DEFAULTS + "[compute]\nnode1 host=192.0.2.1 platform=hgx oem=smc gpu=b300\n")
    requests = []

    def ipmi_run(self, argv):
        requests.append(argv)
        return f"Boot parameter data: {flags}\n" if argv[1] == "bootparam" else "Accepted"

    def unexpected_redfish(*args, **kwargs):
        pytest.fail("IPMI backend touched Redfish")

    monkeypatch.setattr(Ipmi, "_run", ipmi_run)
    monkeypatch.setattr(Redfish, "get", unexpected_redfish)
    result = cli.main(["nodeboot", "node1", "bios", "-i", str(path)])
    assert requests == [
        ["chassis", "bootdev", "bios"],
        ["chassis", "bootparam", "get", "5"],
    ]
    if flags == "8018000000":
        assert result == 0
        assert "One-time BIOS setup verified" in capsys.readouterr().out
    else:
        assert result == 1
        assert "did not confirm" in capsys.readouterr().out


@pytest.mark.parametrize("mode", ["UEFI", "Legacy"])
@pytest.mark.parametrize("backend", ["redfish", None])
def test_supermicro_b300_redfish_bios_sets_and_checks_setup_mode(mode, backend):
    device, calls = make_device(system_id="Tray1")
    device.vars.update({"platform": "hgx", "oem": "smc", "gpu": "b300"})
    device.odm = oem.for_device(device)
    get = device.redfish.get

    def readback(path):
        data = get(path)
        if any(call[0] == "patch" for call in calls):
            data["Boot"].update({
                "BootSourceOverrideEnabled": "Once",
                "BootSourceOverrideTarget": "BiosSetup",
                "BootSourceOverrideMode": mode,
            })
        return data

    device.redfish.get = readback
    if mode == "Legacy":
        assert "BiosSetup" in boot.collect(device, "bios", SimpleNamespace(backend=backend))[0]
    else:
        with pytest.raises(TransportError, match="did not confirm"):
            boot.collect(device, "bios", SimpleNamespace(backend=backend))
    assert calls == [
        ("get", SYSTEM),
        ("patch", SYSTEM, {"Boot": {
            "BootSourceOverrideEnabled": "Once",
            "BootSourceOverrideTarget": "BiosSetup",
            "BootSourceOverrideMode": "Legacy",
        }}, SYSTEM),
        ("get", SYSTEM),
    ]


@pytest.mark.parametrize("adapter", [oem.SmcB300, oem.KaytusKr9288, oem.HpeHgx, oem.Lenovo,
                                     oem.Dgx, oem.Gigabyte, oem.Dell, oem.Wistron])
def test_standard_redfish_override_paths(adapter):
    device, calls = make_device(system_id="Tray1")
    device.odm = adapter()
    base_get = device.redfish.get
    state = {"BootSourceOverrideEnabled": "Disabled"}

    def get(path):
        data = base_get(path)
        data["Boot"].update(state)
        return data

    original = device.redfish.patch

    def patch(path, body, etag_source=None):
        assert set(body["Boot"]) <= {"BootSourceOverrideEnabled", "BootSourceOverrideTarget"}
        state.update(body["Boot"])
        return original(path, body, etag_source)

    device.redfish = SimpleNamespace(get=get, patch=patch)
    opts = SimpleNamespace(backend="redfish", boot_persistent=False)
    boot.collect(device, "pxe", opts)
    assert state == {"BootSourceOverrideEnabled": "Once", "BootSourceOverrideTarget": "Pxe"}
    assert [x[0] for x in calls] == ["get", "patch"]
    calls.clear()
    opts.boot_persistent = True
    boot.collect(device, "disk", opts)
    assert state == {"BootSourceOverrideEnabled": "Continuous", "BootSourceOverrideTarget": "Hdd"}
    assert [x[0] for x in calls] == ["get", "patch", "get"]
    opts.boot_persistent = False
    calls.clear()
    boot.collect(device, "clear", opts)
    assert calls[1] == ("patch", SYSTEM, {"Boot": {"BootSourceOverrideEnabled": "Disabled"}}, SYSTEM)
    assert [x[0] for x in calls] == ["get", "patch", "get"]
    assert all(x[1] == SYSTEM for x in calls)
    calls.clear()
    boot.collect(device, "clear", opts)
    assert calls == [("get", SYSTEM)]


@pytest.mark.parametrize("action,backend,persistent", [
    ("bios", "redfish", True), ("clear", "redfish", True), ("clear", "ipmi", False),
    ("pxe", "ipmi", True), ("disk", None, True)])
def test_invalid_boot_modes_never_write(action, backend, persistent):
    device, calls = make_device()
    with pytest.raises(CapUnsupported):
        boot.collect(device, action, SimpleNamespace(backend=backend, boot_persistent=persistent))
    assert not calls


def test_xe9780_override_requires_link_and_readback():
    from nodetools_runtime.oem.vendors.dell.hgx.models.xe9780 import XE9780
    device, calls = make_device(system_id="System.Embedded.1")
    device.odm = XE9780()
    host = boot.SYSTEMS + "/System.Embedded.1"
    dest = host + "/Settings"
    link = {"@odata.id": "/wrong"}
    state = {"BootSourceOverrideTarget@Redfish.AllowableValues": ["BiosSetup", "Pxe"],
             "BootSourceOverrideEnabled": "Disabled"}

    def get(path):
        calls.append(("get", path))
        if path == host:
            return {"@odata.id": host, "@Redfish.Settings": {"SettingsObject": link}}
        assert path == dest
        return {"@odata.id": dest, "Boot": state.copy()}

    device.redfish.get = get
    opts = SimpleNamespace(backend="redfish")
    with pytest.raises(CapUnsupported):
        boot.collect(device, "bios", opts)
    assert calls == [("get", host)]
    link["@odata.id"] = dest
    calls.clear()
    with pytest.raises(TransportError, match="did not confirm"):
        boot.collect(device, "bios", opts)
    assert calls == [("get", host), ("get", dest), ("patch", dest, {"Boot": {
        "BootSourceOverrideEnabled": "Once", "BootSourceOverrideTarget": "BiosSetup"}}, dest),
        ("get", dest)]
    calls.clear()
    state["BootSourceOverrideEnabled@Redfish.AllowableValues"] = ["Once"]
    opts.boot_persistent = True
    with pytest.raises(CapUnsupported, match="Continuous"):
        boot.collect(device, "pxe", opts)
    assert calls == [("get", host), ("get", dest)]


@pytest.mark.parametrize("vendor", ["dell", "smc"])
@pytest.mark.parametrize("action,selector", [("pxe", "04"), ("disk", "08"), ("cdrom", "14"), ("bios", "18")])
@pytest.mark.parametrize("explicit", [True, False])
def test_ipmi_boot_flags_cli(vendor, action, selector, explicit, tmp_path, monkeypatch, capsys):
    from nodetools_runtime import cli
    from nodetools_runtime.transport.ipmi import Ipmi
    from nodetools_runtime.transport.redfish import Redfish

    path = tmp_path / "inventory.ini"
    path.write_text(DEFAULTS + f"[compute]\nnode1 host=192.0.2.1 platform=hgx oem={vendor} gpu=b300\n")
    calls = []

    setup = action == "bios"
    flag = "80" if setup else "a0"

    def run(self, argv):
        calls.append(argv)
        return f"Boot parameter data: {flag}{selector}000000\n" if argv[1] == "bootparam" else "Accepted"

    if vendor == "dell" and action == "cdrom" and not explicit:
        return check_dell_cdrom(path, monkeypatch, capsys)
    monkeypatch.setattr(Ipmi, "_run", run)
    monkeypatch.setattr(Redfish, "get", lambda *a, **kw: pytest.fail("unexpected Redfish"))
    args = ["nodeboot", "node1", action, "-i", str(path)]
    assert cli.main(args + (["--backend", "ipmi"] if explicit else [])) == 0
    options = [] if setup else ["options=efiboot"]
    assert calls == [["chassis", "bootdev", action, *options],
                     ["chassis", "bootparam", "get", "5"]]
    assert "verified via IPMI" in capsys.readouterr().out


@pytest.mark.parametrize("flags", ["8014000000", "2014000000", "e014000000", "a004000000",
                                    "", "a01400", "a014000000\nBoot parameter data: a014000000", None])
def test_unconfirmed_uefi_never_falls_back(flags):
    device, calls = make_device()
    device.identity["boot_mode"] = "UEFI"

    def run(*args):
        calls.append(args)
        if args[1] == "bootparam":
            if flags is None:
                raise TransportError("timeout")
            return "Boot parameter data: " + flags
        return "accepted"

    device.ipmi.run = run
    with pytest.raises(boot.BootUnconfirmed):
        boot.collect(device, "cdrom", None)
    assert calls == [("chassis", "bootdev", "cdrom", "options=efiboot"),
                     ("chassis", "bootparam", "get", "5")]


def test_legacy_and_shared_template_do_not_force_efi():
    device, calls = make_device(ipmi_output="Boot parameter data: 8008000000")
    device.profile = {"boot_mode": "UEFI"}
    boot.collect(device, "disk", None)
    device.vars.update(platform="hgx", oem="dell", gpu="b300")
    device.odm = oem.for_device(device)
    device.identity["boot_mode"] = "Legacy"
    boot.collect(device, "disk", SimpleNamespace(backend="ipmi"))
    assert calls == [("ipmi", ("chassis", "bootdev", "disk")),
                     ("ipmi", ("chassis", "bootparam", "get", "5"))] * 2


@pytest.mark.parametrize("mode", ["UEFI", "Legacy", None])
@pytest.mark.parametrize("action,selector", [("pxe", "04"), ("disk", "08"), ("cdrom", "14"), ("bios", "18")])
def test_generic_ipmi_boot_modes(mode, action, selector):
    efi = mode == "UEFI" and action != "bios"
    flag = "a0" if efi else "80"
    device, calls = make_device(ipmi_output=f"Boot parameter data: {flag}{selector}000000")
    device.identity["boot_mode"] = mode
    assert "verified via IPMI" in boot.collect(device, action, None)[0]
    options = ("options=efiboot",) if efi else ()
    assert calls == [("ipmi", ("chassis", "bootdev", action, *options)),
                     ("ipmi", ("chassis", "bootparam", "get", "5"))]


@pytest.mark.parametrize("flags", ["a018000000", "0018000000", "c018000000", "8004000000", ""])
def test_generic_setup_rejects_wrong_flags_without_fallback(flags):
    device, calls = make_device(ipmi_output=f"Boot parameter data: {flags}")
    device.identity["boot_mode"] = "UEFI"
    with pytest.raises(boot.BootUnconfirmed):
        boot.collect(device, "bios", None)
    assert calls == [("ipmi", ("chassis", "bootdev", "bios")),
                     ("ipmi", ("chassis", "bootparam", "get", "5"))]


def check_dell_cdrom(path, monkeypatch, capsys, case="success"):
    from nodetools_runtime import cli
    from nodetools_runtime.transport.ipmi import Ipmi
    from nodetools_runtime.transport.redfish import Redfish

    system = "/redfish/v1/Systems/System.Embedded.1"
    manager = "/redfish/v1/Managers/iDRAC.Embedded.1/Oem/Dell/DellAttributes/iDRAC.Embedded.1"
    state = {"BootOrder": ["Boot0004"], "BootSourceOverrideEnabled": "Disabled"}
    attrs = {"ServerBoot.1.FirstBootDevice": "Normal", "ServerBoot.1.BootOnce": "Enabled"}
    wanted = {"ServerBoot.1.FirstBootDevice": "VCD-DVD", "ServerBoot.1.BootOnce": "Enabled"}
    if case == "busy":
        state["BootSourceOverrideEnabled"] = "Continuous"
    calls = []

    def get(self, uri, **kwargs):
        row = {"@odata.id": uri}
        if uri == system:
            row.update(Model="PowerEdge XE9780", Manufacturer="Dell Inc.", Boot=state.copy())
        elif uri == manager:
            row["Attributes"] = attrs.copy()
        else:
            assert uri == system + "/VirtualMedia/1"
            row.update(Inserted=case != "empty", ImageName="test.iso", ConnectedVia="URI",
                       MediaTypes=["CD", "DVD", "USBStick"])
        return row

    def patch(self, uri, body, **kwargs):
        calls.append((uri, body))
        if case == "rejected":
            return 400, {}
        if case != "unconfirmed":
            attrs.update(body["Attributes"])
        state.update(BootSourceOverrideEnabled="Once", BootSourceOverrideTarget=None)
        if case == "order":
            state["BootOrder"] = ["Boot0008"]
        return 200, {}

    monkeypatch.setattr(Ipmi, "_run", lambda *args: pytest.fail("unexpected IPMI"))
    monkeypatch.setattr(Redfish, "get", get)
    monkeypatch.setattr(Redfish, "patch", patch)
    args = ["nodeboot", "node1", "cdrom", "-i", str(path)]
    if case == "success":
        assert cli.main(args) == 0
        assert "VCD-DVD" in capsys.readouterr().out
        args.extend(["--mode", "auto"])
        assert cli.main(args) == 0
    else:
        assert cli.main(args) == 1
    assert calls == ([] if case in ("empty", "busy") else [(manager, {"Attributes": wanted})])


@pytest.mark.parametrize("case", ["busy", "empty", "rejected", "order", "unconfirmed"])
def test_dell_cdrom_guards(case, tmp_path, monkeypatch, capsys):
    path = tmp_path / "inventory.ini"
    path.write_text(DEFAULTS + "[compute]\nnode1 host=192.0.2.1 platform=hgx oem=dell gpu=b300\n")
    check_dell_cdrom(path, monkeypatch, capsys, case)


@pytest.mark.parametrize("action,selector", [("pxe", "04"), ("disk", "08"), ("cdrom", "14")])
@pytest.mark.parametrize("mode", ["uefi", "legacy"])
def test_cli_forced_ipmi_mode(action, selector, mode, tmp_path, monkeypatch):
    from nodetools_runtime import cli
    from nodetools_runtime.transport.ipmi import Ipmi
    from nodetools_runtime.transport.redfish import Redfish

    path = tmp_path / "inventory.ini"
    host = "oem=dell platform=hgx gpu=b300" if action == "cdrom" or mode == "legacy" else ""
    path.write_text(DEFAULTS + f"[compute]\nnode1 host=192.0.2.1 {host}\n")
    calls = []

    def run(self, argv):
        calls.append(argv)
        flag = "a0" if mode == "uefi" else "80"
        return f"Boot parameter data: {flag}{selector}000000" if argv[1] == "bootparam" else "Accepted"

    monkeypatch.setattr(Ipmi, "_run", run)
    monkeypatch.setattr(Redfish, "get", lambda *a, **kw: pytest.fail("unexpected Redfish"))
    assert cli.main(["nodeboot", "node1", action, "--mode", mode, "-i", str(path)]) == 0
    extra = ["options=efiboot"] if mode == "uefi" else []
    assert calls == [["chassis", "bootdev", action, *extra], ["chassis", "bootparam", "get", "5"]]


@pytest.mark.parametrize("action", ["bios", "clear"])
@pytest.mark.parametrize("mode", ["uefi", "legacy"])
def test_cli_invalid_override_mode(action, mode, tmp_path, monkeypatch, capsys):
    from nodetools_runtime import cli
    from nodetools_runtime.transport.redfish import Redfish

    path = tmp_path / "inventory.ini"
    path.write_text(DEFAULTS + "[compute]\nnode1 host=192.0.2.1\n")
    monkeypatch.setattr(Redfish, "get", lambda *a, **kw: pytest.fail("unexpected Redfish"))
    args = ["nodeboot", "node1", action, "--backend", "redfish", "--mode", mode, "-i", str(path)]
    assert cli.main(args) != 0
    result = capsys.readouterr()
    assert "--mode" in result.err + result.out


@pytest.mark.parametrize("action,target", [("pxe", "Pxe"), ("disk", "Hdd"), ("cdrom", "Cd")])
@pytest.mark.parametrize("persistent", [True, False])
@pytest.mark.parametrize("mode", ["Legacy", "UEFI"])
def test_redfish_explicit_mode(action, target, persistent, mode):
    device, calls = make_device(system_id="Tray1")
    base_get = device.redfish.get
    expected = {"BootSourceOverrideEnabled": "Continuous" if persistent else "Once",
                "BootSourceOverrideTarget": target, "BootSourceOverrideMode": mode}

    def get(path):
        row = base_get(path)
        row["Boot"].update(expected if len(calls) > 1 else {"BootSourceOverrideEnabled": "Disabled"})
        return row

    device.redfish.get = get
    opts = SimpleNamespace(backend="redfish", boot_mode=mode.lower(), boot_persistent=persistent)
    boot.collect(device, action, opts)
    assert calls == [("get", SYSTEM), ("patch", SYSTEM, {"Boot": expected}, SYSTEM), ("get", SYSTEM)]


@pytest.mark.parametrize("unsupported", [True, False])
def test_redfish_mode_must_be_supported_and_confirmed(unsupported):
    device, calls = make_device(system_id="Tray1")
    base_get = device.redfish.get

    def get(path):
        row = base_get(path)
        row["Boot"].update(BootSourceOverrideMode="Legacy", BootSourceOverrideEnabled="Once",
                           BootSourceOverrideTarget="Pxe")
        if unsupported:
            row["Boot"]["BootSourceOverrideMode@Redfish.AllowableValues"] = ["Legacy"]
        return row

    device.redfish.get = get
    with pytest.raises(CapUnsupported if unsupported else TransportError):
        boot.collect(device, "pxe", SimpleNamespace(backend="redfish", boot_mode="uefi"))
    assert [x[0] for x in calls] == (["get"] if unsupported else ["get", "patch", "get"])
