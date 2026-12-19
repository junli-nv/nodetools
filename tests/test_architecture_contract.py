"""Compatibility with ae00fcb. Baseline updates require maintainer review."""
import argparse
import ast
from importlib.util import resolve_name
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from nodetools_runtime import config
from nodetools_runtime.commands import arguments, context
from nodetools_runtime.core import inventory
from test_help_examples import catalog

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "nodetools_runtime"
BASE = ROOT / "tests/fixtures/architecture-ae00fcb.json"
EXTENSIONS = ("nodetools_runtime/oem/vendors/", "docs/hardware/", "tests/fixtures/")


def layout():
    files = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached"], cwd=ROOT
    ).decode().split("\0")
    dirs = {str(d) for f in files if f and (ROOT / f).exists()
            for d in Path(f).parents if d != Path(".")}
    modules = {p.relative_to(ROOT).as_posix() for p in PACKAGE.rglob("*.py")}
    dirs.update(str(d) for f in modules for d in Path(f).parents if d != Path("."))
    return sorted(dirs), sorted(modules)


def check_layout(old, dirs, modules):
    for name in sorted(set(old["directories"]) - set(dirs)):
        pytest.fail("Missing baseline directory: " + name)
    for name in sorted(set(dirs) - set(old["directories"])):
        if not name.startswith(EXTENSIONS):
            pytest.fail("New structural directory needs review: " + name)
    for name in sorted(set(old["modules"]) - set(modules)):
        pytest.fail("Moved or deleted runtime module: " + name)


def imports(source, package):
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            for alias in node.names:
                yield node.lineno, base + "." + alias.name


def layer(module):
    parts = module.split(".")
    if parts[0] != PACKAGE.name or len(parts) < 2:
        return None
    if parts[1:3] == ["oem", "vendors"]:
        return "vendors"
    return parts[1]


def edges():
    for path in sorted(PACKAGE.rglob("*.py")):
        rel = path.relative_to(ROOT)
        package = ".".join(rel.parent.parts)
        origin = layer(package + "." + path.stem)
        for line, name in imports(path.read_text(encoding="utf-8"), package):
            target = layer(name)
            if target and origin != target:
                yield origin + " -> " + target, f"{rel}:{line} imports {name}"


def test_layout_and_dependencies():
    old = json.loads(BASE.read_text())
    check_layout(old, *layout())
    for edge, location in edges():
        assert edge in old["edges"], f"{location} introduces {edge}"


def parser_contract(parser, route, result):
    fields = {}
    result[route] = fields
    positions = []
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, child in action.choices.items():
                parser_contract(child, route + " " + name, result)
            fields["@subcommands"] = [action.dest, action.required, action.default]
            continue
        if not action.option_strings:
            positions.append(action.dest)
        kind = getattr(action.type, "__qualname__", None)
        # Baseline order: destination, action, type, arity, required, default, constant, choices.
        signature = [action.dest, type(action).__name__, kind, action.nargs, action.required,
                     action.default, action.const, sorted(action.choices or (), key=str)]
        for key in action.option_strings or [action.dest]:
            fields[key] = signature
    fields["@positions"] = positions
    fields["@groups"] = [
        [group.required, sorted(key for action in group._group_actions
                                for key in action.option_strings or [action.dest])]
        for group in parser._mutually_exclusive_groups
    ]


def cli_contract():
    parsers = {}
    for name, parser in catalog().items():
        parser_contract(parser, name, parsers)
    return json.loads(json.dumps(parsers, default=str))


def effective_signature(key, spec):
    # argparse versions disagree on required for zero-or-more positionals.
    # The arity still permits zero values. Named options keep their required flag.
    if not key.startswith("-") and spec[3] == "*":
        return spec[:4] + [False] + spec[5:]
    return spec


def check_parser(route, old, current):
    for key, before in old.items():
        if key.startswith("@"):
            continue
        after = current.get(key)
        label = route + " " + key
        assert after is not None, "Missing argument: " + label
        before = effective_signature(key, before)
        after = effective_signature(key, after)
        assert before[:-1] == after[:-1], "Changed argument or default: " + label
        assert set(before[-1]) <= set(after[-1]), "Removed choice: " + label
        assert before[-1] or not after[-1], "Restricted choices: " + label
    for key, spec in current.items():
        if key not in old and not key.startswith("@"):
            assert not effective_signature(key, spec)[4], f"{route} adds required argument {key}"
    assert current["@positions"][:len(old["@positions"])] == old["@positions"], route
    if "@subcommands" in old or "@subcommands" in current and current["@subcommands"][1]:
        assert old.get("@subcommands") == current.get("@subcommands"), route
    groups = [[required, [k for k in keys if k in old]]
              for required, keys in current["@groups"] if required or any(k in old for k in keys)]
    assert sorted(groups) == sorted(old["@groups"]), "Changed mutual exclusion: " + route


def test_cli_contract():
    old = json.loads(BASE.read_text())
    actual = cli_contract()
    for route, fields in old["cli"].items():
        assert route in actual, "Missing command: " + route
        check_parser(route, fields, actual[route])
    for name, actions in old["actions"].items():
        now = config.INFO_ACTIONS[name]
        assert set(actions) <= set(now) and list(now[:1]) == actions[:1], name
    for name, target in old["routes"].items():
        assert name in arguments.NODE_PROGRAMS and (ROOT / name).is_file(), name
        assert list({**arguments.INFO_COMMANDS, **arguments.SENSOR_COMMANDS}.get(name, ())) == target, name


def consumed_keys():
    keys = set()
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("get", "default", "default_bool") and node.args):
                continue
            owner = node.func.value
            name = getattr(owner, "id", getattr(owner, "attr", ""))
            key = getattr(node.args[0], "value", None)
            if (name in ("host", "vars", "inv", "inventory", "defaults", "all_vars")
                    and isinstance(key, str) and key.isidentifier() and key.islower()
                    and key not in ("generation", "system_model", "product_vendor", "model")):
                keys.add(key)
    return sorted(keys)


def applied(inv, **overrides):
    args = SimpleNamespace(**dict({"jobs": None, "timeout": None}, **overrides))
    options = SimpleNamespace()
    context._apply_defaults(options, inv, args)
    return vars(options)


def test_inventory_contract():
    old = json.loads(BASE.read_text())["inventory"]
    missing = set(old["fields"]) - set(consumed_keys())
    assert not missing, f"Inventory field readers missing: {sorted(missing)}"
    assert set(old["resources"]) <= set(inventory.RESOURCE_ID_KEYS)
    assert set(old["platforms"]) <= set(inventory.PLATFORMS)
    assert old["roles"].items() <= config.ROLE_GROUPS.items()
    assert set(old["credentials"]) == set(inventory.CREDENTIALS)
    actual = applied(inventory.Inventory())
    for key, value in old["defaults"].items():
        assert key in actual and actual[key] == value, f"Changed inventory default: {key}"
    settings = """[nodehealth:defaults]
jobs=7
timeout=11
node_timeout=42
redfish_timeout=6
redfish_connect_timeout=2
summary=yes
[all:vars]
gpu=b100
bmc_username=test
bmc_password=fixture
ipmi_bmc_username=ipmi
ipmi_bmc_password=fixture
[compute:vars]
platform=HGX
oem=SMC
gpu=B200
[compute]
"""
    for key in old["addresses"]:
        inv = inventory.Inventory.from_text(settings + f"n1 {key}=192.0.2.1 gpu=B300 system_id=SYS\nn2\n")
        host = inv.hosts["n1"]
        assert host.address == "192.0.2.1", key
        assert (host.role, host.get("oem"), host.get("platform")) == ("compute", "smc", "hgx")
        assert (host.get("system_id"), host.get("gpu"), inv.hosts["n2"].get("gpu")) == ("SYS", "b300", "b200")
        values = applied(inv)
        assert (values["jobs"], values["timeout"], values["node_timeout"], values["summary"]) == (7, 11, 42, True)
        assert (float(values["redfish_timeout"]), float(values["redfish_connect_timeout"])) == (6, 2)
        assert applied(inv, timeout=3)["timeout"] == 3
    for key in ("generation", "system_model", "model", "product_vendor", "bmc_user"):
        with pytest.raises(inventory.InventoryError, match=key):
            inventory.Inventory.from_text(settings + f"n1 {key}=removed\n")


def test_packaged_entry_points():
    old = json.loads(BASE.read_text())
    scripts = (ROOT / "pyproject.toml").read_text().split("[project.scripts]")[1].split("\n[")[0]
    for name, target in old["scripts"].items():
        assert (ROOT / name).is_file(), name
        assert any(line.partition("=")[0].strip() == name and
                   line.partition("=")[2].strip().strip("\"'") == target
                   for line in scripts.splitlines()), name


def test_aliases():
    assert arguments.normalize_command("list") == "nodelist"
    assert arguments.normalize_command("ping") == "nodeping"


@pytest.mark.parametrize("cap", ["psu", "temp"])
def test_dynamic_inventory_fields(monkeypatch, cap):
    import os
    import time
    from nodetools_runtime.core import runtime
    from nodetools_runtime.transport import ssh

    host = inventory.Inventory.from_text(f"""[nvswitch]
sw nvswitch_{cap}_backend=nvos
[nvswitch:vars]
role=nvswitch
platform=nvl
oem=nvidia
bmc_username=fixture
bmc_password=fixture
nvswitch_sensor_backend=bmc
nvswitch_os_host=example.invalid
nvswitch_os_user=operator
nvswitch_os_password=example
""").hosts["sw"]
    options = SimpleNamespace(user=None, password=None, timeout=3, action=None)

    def fake_run(argv, **kwargs):
        assert argv[-4:] == ["operator", "--", "example.invalid", "fixture"]
        assert os.read(kwargs["pass_fds"][0], 32) == b"example\n"
        return "mocked"

    monkeypatch.setattr(ssh, "subprocess", SimpleNamespace(run=fake_run, DEVNULL=subprocess.DEVNULL))
    assert ssh.run(host, options, "fixture", time.monotonic() + 3) == "mocked"
    called = []
    monkeypatch.setattr(runtime.nvos, "collect", lambda h, c, o: called.append(c) or [])
    runner = runtime.Runner(cap, options)
    monkeypatch.setattr(runner, "_result", lambda *a, **kw: kw)
    assert runner._one(host) == {"readings": []}
    assert called == [cap]


def test_guard_examples(monkeypatch):
    import copy
    old = json.loads(BASE.read_text())
    dirs, modules = old["directories"], old["modules"]
    check_layout(old, dirs + ["nodetools_runtime/oem/vendors/example/hgx"], modules)
    with pytest.raises(pytest.fail.Exception, match="Missing baseline directory"):
        check_layout(old, dirs[1:], modules)
    with pytest.raises(pytest.fail.Exception, match="structural directory"):
        check_layout(old, dirs + ["nodetools_runtime/other"], modules)
    with pytest.raises(pytest.fail.Exception, match="runtime module"):
        check_layout(old, dirs, modules[1:])
    for statement in ("from ..commands import context", "import nodetools_runtime.commands.context"):
        _, name = next(imports(statement, "nodetools_runtime.transport"))
        assert "transport -> " + layer(name) not in old["edges"]
    route = "nodetools nodeinventory"
    original = old["cli"][route]
    changed = copy.deepcopy(original)
    changed["--extra"] = ["extra", "_StoreAction", None, None, False, None, None, []]
    check_parser(route, original, changed)
    changed["--extra"][4] = True
    with pytest.raises(AssertionError, match="required"):
        check_parser(route, original, changed)
    changed = copy.deepcopy(original)
    changed["--gpu"][5] = True
    with pytest.raises(AssertionError, match="--gpu"):
        check_parser(route, original, changed)
    del changed["--gpu"]
    with pytest.raises(AssertionError, match="--gpu"):
        check_parser(route, original, changed)
    monkeypatch.setattr(inventory, "RESOURCE_ID_KEYS", ("system_id",))
    with pytest.raises(AssertionError):
        test_inventory_contract()


def test_zero_or_more_positionals_across_argparse_versions():
    parser = argparse.ArgumentParser()
    action = parser.add_argument("selector", nargs="*")
    assert parser.parse_args([]).selector == []
    assert parser.parse_args(["n1", "n2"]).selector == ["n1", "n2"]
    signatures = {}
    for flag in (True, False):
        action.required = flag
        parser_contract(parser, flag, signatures)
    check_parser("nodelist", signatures[True], signatures[False])
    spec = signatures[True]["selector"]
    assert effective_signature("--selector", spec)[4] is True
    signatures[False]["selector"][3] = "+"
    with pytest.raises(AssertionError, match="selector"):
        check_parser("nodelist", signatures[True], signatures[False])
