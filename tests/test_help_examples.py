"""Audit help examples by parsing only; never execute example operations."""

import argparse
import importlib
from pathlib import Path
import re
import shlex
from unittest.mock import patch

import pytest

from nodetools_runtime.commands import arguments, firmware_cli, switch_health
from nodetools_runtime import cli

ROOT = Path(__file__).resolve().parents[1]


class ParserCaptured(Exception):
    pass


def capture(factory):
    found = []
    def stop(parser, *args, **kwargs):
        found.append(parser)
        raise ParserCaptured()
    with patch.object(argparse.ArgumentParser, "parse_args", stop), \
         patch.object(argparse.ArgumentParser, "parse_intermixed_args", stop):
        with pytest.raises(ParserCaptured):
            factory()
    assert len(found) == 1
    return found[0]


def catalog():
    roots = {"nodetools": arguments.build_parser(), "nodefw": firmware_cli.parser("nodefw")}
    for name in ("nodebmc", "nodetask", "nodefru"):
        roots[name] = capture(lambda: cli.main([name, "--help"]))
    for path in (ROOT / "nodetools_runtime").rglob("*.py"):
        text = path.read_text()
        if '__name__ == "__main__"' not in text or "ArgumentParser(" not in text:
            continue
        if path.stem == "switch_health":
            continue
        name = ".".join(path.relative_to(ROOT).with_suffix("").parts)
        module = importlib.import_module(name)
        roots[name] = capture(lambda: module.main(["--help"]))
        if " " not in roots[name].prog:
            roots.setdefault(roots[name].prog, roots[name])
    for path in ROOT.iterdir():
        if not path.is_file() or path.is_symlink() or not path.stat().st_mode & 0o111:
            continue
        text = path.read_text()
        match = re.search(r"exec python3 -m nodetools_runtime\.commands\.switch_health (\w+)", text)
        if match:
            name = match[1]
            roots[name] = capture(lambda: switch_health.main(name, ["--help"]))
        elif path.name.startswith("gen_") and "<<'PY'\n" in text:
            source = text.split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
            roots[path.name] = capture(lambda: exec(compile(source, str(path), "exec"), {}))
    return roots


def walk(parser, seen=None):
    seen = set() if seen is None else seen
    if id(parser) in seen:
        return
    seen.add(id(parser))
    yield parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for child in action.choices.values():
                yield from walk(child, seen)


def routes(roots):
    result = dict(roots)
    for action in roots["nodetools"]._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name in action.choices:
                result.setdefault(name, roots["nodetools"])
    return result


def examples(parser):
    for text in (parser.description, parser.epilog):
        active = False
        for line in (text or "").splitlines():
            if line.strip() == "Examples":
                active = True
                continue
            if not active or not line.startswith("  ") or not line.strip():
                continue
            if line.startswith("  # "):
                continue
            tokens = shlex.split(line.strip())
            if tokens and not re.match(r"^\w+=", tokens[0]):
                yield line.strip(), tokens


def parse_example(tokens, lookup):
    parts, parsed = [[]], []
    for token in tokens:
        if token == "|":
            parts.append([])
        else:
            parts[-1].append(token)
    for part in parts:
        name, args = (part[0][len("./"):] if part[0].startswith("./") else part[0]), part[1:]
        if name in ("python", "python3") and args[:1] == ["-m"]:
            name, args = args[1], args[2:]
        assert name in lookup, "unknown example command: " + name
        parser = lookup[name]
        if parser.prog == "nodetools" and name != "nodetools":
            args = [name, *args]
        namespace = parser.parse_args(args)
        current, matched = parser, {id(parser)}
        while True:
            sub = next((a for a in current._actions if isinstance(a, argparse._SubParsersAction)), None)
            choice = getattr(namespace, sub.dest, None) if sub else None
            if not sub or choice not in sub.choices:
                break
            current = sub.choices[choice]
            matched.add(id(current))
        parsed.append((namespace, matched))
    return parsed


def test_all_public_help_examples_are_visible_and_parse():
    roots = catalog()
    lookup = routes(roots)
    parsers = {id(p): p for root in roots.values() for p in walk(root)}
    count = 0
    for parser in parsers.values():
        visible, lines = parser.format_help(), list(examples(parser))
        assert lines, "missing help examples: " + parser.prog
        own_example = False
        for text, tokens in lines:
            assert text in visible, "example is not visible: " + parser.prog
            try:
                parsed = parse_example(tokens, lookup)
            except SystemExit as exc:
                pytest.fail(f"{parser.prog}: example rejected ({exc.code}): {text}")
            own_example |= any(id(parser) in matched for _, matched in parsed)
            count += 1
        assert own_example, "examples do not demonstrate this command: " + parser.prog
    print(f"Audited {len(parsers)} help scopes and {count} example lines")


def test_package_entrypoints_are_in_help_catalog():
    lookup = routes(catalog())
    section = (ROOT / "pyproject.toml").read_text().split("[project.scripts]", 1)[1].split("\n[", 1)[0]
    names = set(re.findall(r"(?m)^(\w+)\s*=", section))
    assert names and names <= lookup.keys()


def test_bmc_help_covers_every_action_and_user_workflow():
    roots = catalog()
    root = roots["nodeos"]
    parser = next(a for a in root._actions
                  if isinstance(a, argparse._SubParsersAction)).choices["bmc"]
    namespaces = [ns for _, tokens in examples(parser)
                  for ns, _ in parse_example(tokens, routes(roots))]
    choices = next(a.choices for a in parser._actions if a.dest == "action")
    assert set(choices) <= {ns.action for ns in namespaces}
    assert any(ns.action == "adduser" and ns.account_password for ns in namespaces)
    assert any(ns.action == "moduser" and ns.account_password for ns in namespaces)
    assert any(ns.action == "deluser" and ns.account and not ns.account_password for ns in namespaces)
    assert any(ns.action == "listuser" and not ns.account for ns in namespaces)
    assert any(ns.action == "listuser" and ns.account for ns in namespaces)
    assert any("[" in ns.nodes for ns in namespaces)
    assert "--channel" not in parser.format_help()
    assert "--id" not in parser.format_help()


@pytest.mark.parametrize("program", [
    "gen_hosts.sh", "gen_passwd.sh", "ibswhc", "ibswmon", "spxswhc", "spxswmon",
])
def test_auxiliary_help_prints_examples_without_operations(program, tmp_path):
    import os
    import subprocess
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(["/bin/bash", str(ROOT / program), "--help"],
                            cwd=tmp_path, env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert "Examples" in result.stdout and "./" + program in result.stdout
    assert not list(tmp_path.iterdir())


def test_all_supported_help_variants_preserve_examples():
    from contextlib import redirect_stdout
    from io import StringIO
    roots = catalog()
    parsers = {id(p): p for root in roots.values() for p in walk(root)}
    count = 0
    for parser in parsers.values():
        flags = {flag for action in parser._actions for flag in action.option_strings
                 if flag.startswith("--help")}
        for flag in flags:
            output = StringIO()
            with redirect_stdout(output), pytest.raises(SystemExit) as result:
                parser.parse_args([flag])
            assert result.value.code == 0, (parser.prog, flag)
            text = output.getvalue()
            assert_examples_follow_parameters(parser, text, chinese="zh" in flag)
            title = "示例" if "zh" in flag else "Examples"
            body = text.split("\n" + title + "\n", 1)[1].splitlines()
            for index, line in enumerate(body):
                if not line:
                    continue
                if line.startswith(" "):
                    assert re.match(r"^  [^ ]", line), (parser.prog, flag, line)
                else:
                    assert not line.endswith((".", "。")), (parser.prog, flag, line)
                    assert body[index + 1].startswith("  "), (parser.prog, flag, line)
            if parser.prog == "nodeos HOSTS bmc":
                commands = [line for line in body if line.startswith("  nodeos ")]
                assert " listuser" in commands[0] and " deluser" in commands[-1]
            for example, _ in examples(parser):
                assert example in text, (parser.prog, flag, example)
            count += 1
    print(f"Audited {count} supported help variants")


def test_every_public_command_scope_supports_debug():
    parsers = {id(p): p for root in catalog().values() for p in walk(root)}
    for parser in parsers.values():
        options = parser._option_string_actions
        assert {"-x", "--debug"} <= options.keys(), parser.prog
        assert options["-x"] is options["--debug"]
        assert options["-x"].dest == "debug"
    print(f"Audited debug support in {len(parsers)} public help scopes")


def assert_examples_follow_parameters(parser, text, chinese=False):
    from nodetools_runtime.commands.help_language import _translate
    title = _translate("Examples") if chinese else "Examples"
    headings = list(re.finditer(r"(?m)^" + re.escape(title) + r"\s*$", text))
    assert len(headings) == 1, parser.prog
    for group in parser._action_groups:
        if not group.title or group.title == argparse.SUPPRESS:
            continue
        name = _translate(group.title) if chinese else group.title
        match = re.search(r"(?m)^" + re.escape(name) + r":\s*$", text)
        if match:
            assert match.start() < headings[0].start(), parser.prog


def test_all_public_help_uses_intro_parameters_examples_order():
    parsers = {id(p): p for root in catalog().values() for p in walk(root)}
    for parser in parsers.values():
        assert not re.search(r"(?m)^Examples\s*$", parser.description or ""), parser.prog
        assert re.search(r"(?m)^Examples\s*$", parser.epilog or ""), parser.prog
        assert_examples_follow_parameters(parser, parser.format_help())


def test_help_languages_and_vendor_workflows():
    from contextlib import redirect_stdout
    from io import StringIO

    roots = catalog()
    parsers = {id(p): p for root in roots.values() for p in walk(root)}
    for parser in parsers.values():
        flags = {"--help", "--help-zh", "--help-full", "--help-full-zh"}
        assert flags <= parser._option_string_actions.keys(), parser.prog
        for text, _ in examples(parser):
            assert not re.search(r"\bHGX(?:\d|\[)", text), text
    commands = next(a.choices for a in roots["nodetools"]._actions
                    if isinstance(a, argparse._SubParsersAction))
    vm = commands["nodevm"]
    en = vm.format_help()
    out = StringIO()
    with redirect_stdout(out), pytest.raises(SystemExit) as result:
        vm.parse_args(["--help-zh"])
    assert result.value.code == 0
    zh = out.getvalue()
    for text in (en, zh):
        url = "nfs://192.0.2.10/iso/ubuntu.iso"
        assert text.index("aivres01 mount " + url) < text.index("aivres01 eject " + url)
        assert text.index("aivres01 eject " + url) < text.index("aivres01 umount")
        assert text.index("compal01 eject") < text.index("compal01 stop smb://")
        assert "dgx-b300-01 mount nfs://" in text
        assert "smc01 mount http://" in text and "dell01 mount http://" in text
        assert "wistron-gb300-01 eject smb://" in text
    assert "If eject fails" in en and "弹出失败" in zh and "If eject fails" not in zh
    fan = commands["nodefan"].format_help()
    for host in re.findall(r"nodefan (\S+) max --dry-run", fan):
        assert "nodefan " + host + " auto" in fan


@pytest.mark.parametrize("flag", ["--help", "--help-full", "--help-zh", "--help-full-zh"])
def test_rf_help_examples(flag, capsys):
    from nodetools_runtime.commands import rf
    with pytest.raises(SystemExit) as result:
        rf.main([flag])
    assert result.value.code == 0
    text = capsys.readouterr().out
    assert ("示例" if flag.endswith("-zh") else "Examples") in text
    for command in re.findall(r"^  \./rf(.*)$", text, re.M):
        rf.parser(False).parse_args(shlex.split(command.split("|")[0]))


@pytest.mark.parametrize("prefix", [[], ["nodetools"]])
def test_action_completion_independent_of_help_layout(prefix):
    from nodetools_runtime.commands.completion import candidates
    for command, host, words in (
        ("nodevm", "compal01", {"mount", "insert", "stop", "diagnose", "eject", "umount"}),
        ("nodefan", "netweb01", {"max", "auto", "low", "opt", "check"}),
    ):
        args = prefix + [command, host, ""]
        assert words <= set(candidates(args, len(args) - 1))


@pytest.mark.parametrize("flag", ["--help", "--help-zh", "--help-full", "--help-full-zh"])
def test_boot_help_workflow_order(flag, capsys):
    change = "nodenetboot smc01 prefer --type cx7 --port 2"
    for command, intro, steps in (
        ("nodeboot", "启动设备", ["nodeboot smc01 pxe", "nodeboot smc01 disk",
                             "nodeboot smc01 bios", "nodeboot smc01 cdrom",
                             "nodeboot aivres01 pxe --backend redfish --persistent",
                             "nodeboot aivres01 clear --backend redfish"]),
        ("nodebootorder", "查看当前启动顺序", ["nodebootorder smc01", "nodebootorder 'smc[01-05]'"]),
        ("nodenetboot", "查看 PXE 网口", ["nodenetboot smc01 list", "nodebootorder smc01",
                                     change + " --dry-run", change, "nodebootorder smc01",
                                     "nodenetboot smc01 status"]),
    ):
        with pytest.raises(SystemExit) as result:
            arguments.parse_args([command, flag])
        assert result.value.code == 0
        text = capsys.readouterr().out
        if flag.endswith("-zh"):
            assert intro in text.splitlines()[2]
        lines = [line.strip() for line in text.splitlines()]
        start = 0
        for step in steps:
            start = lines.index(step, start) + 1


@pytest.mark.parametrize("flag", ["--help", "--help-zh", "--help-full", "--help-full-zh"])
def test_vendor_notes_stay_with_their_command(flag, capsys):
    from nodetools_runtime import oem
    for name in ("nodebios", "nodefan", "nodevm", "nodeboot", "nodenetboot"):
        with pytest.raises(SystemExit) as result:
            arguments.parse_args([name, flag])
        assert result.value.code == 0
        text = capsys.readouterr().out
        lines = text.splitlines()
        for title, rows in oem.help_examples(name):
            pos = lines.index(title) + 1
            for row in rows:
                if not lines[pos]:
                    pos += 1
                expected = row if isinstance(row, str) else "# " + row[int(flag.endswith("-zh"))]
                assert lines[pos] == "  " + expected
                pos += 1
        if name == "nodebios":
            assert "Optimal" not in text
            assert text.index("nodebios smc01 pending") < text.index("EPB") < text.index("SYS-822GS-NB3RT")
        if name == "nodefan":
            assert text.index("nodefan smc01 auto") < text.index("Optimal")
