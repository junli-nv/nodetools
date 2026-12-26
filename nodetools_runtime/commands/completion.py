"""Bash completion from the live CLI definitions; never query devices."""

import argparse
import os
from pathlib import Path
import re
import shlex
import sys
import tempfile

from nodetools_runtime.errors import NodetoolsError


def catalog():
    from nodetools_runtime.commands import arguments, firmware_cli, management_cli, os_cli
    root = arguments.build_parser()
    children = next(a.choices for a in root._actions
                    if isinstance(a, argparse._SubParsersAction))
    result = dict(children)
    result.update({name: management_cli.parser(name)
                   for name in ("nodebmc", "nodetask", "nodefru")})
    result["nodefw"] = firmware_cli.parser("nodefw")
    result["nodeos"] = os_cli.build_parser()
    result["nodetools"] = root
    return result


def _subcommands(parser):
    return next((a.choices for a in parser._actions
                 if isinstance(a, argparse._SubParsersAction)), {})


def candidates(words, index):
    """Return prefix-matched words. File paths use Bash's native fallback."""
    from nodetools_runtime.config import inventory_path
    from nodetools_runtime.core.inventory import Inventory

    if not words or index < 1 or index > len(words):
        return []
    current = words[index] if index < len(words) else ""
    commands = catalog()
    program = Path(words[0]).name
    parser = commands.get(program)
    if parser is None:
        return []
    before = words[1:index]
    pending = None
    position = 0
    for word in before:
        if pending is not None:
            pending = None
            continue
        option = parser._option_string_actions.get(word.split("=", 1)[0])
        if word.startswith("-") and option is not None:
            if option.nargs != 0 and "=" not in word:
                pending = option
            continue
        children = _subcommands(parser)
        if parser is commands["nodetools"]:
            children = {**commands, **children}
        if word in children:
            parser = children[word]
            position = 0
        else:
            position += 1

    options = {flag for action in parser._actions for flag in action.option_strings}
    if pending is not None:
        values = set(map(str, pending.choices or ()))
    elif current.startswith("-"):
        values = options
    else:
        values = set(_subcommands(parser))
        if parser is commands["nodetools"]:
            values.update(commands)
            values.discard("nodetools")
        positional = [a for a in parser._actions if not a.option_strings
                      and not isinstance(a, argparse._SubParsersAction)]
        action = positional[min(position, len(positional)-1)] if positional else None
        if action is not None and action.choices:
            values.update(map(str, action.choices))
        if action is not None and action.dest in ("action", "action_opt"):
            if hasattr(parser, "action_words"):
                values.update(parser.action_words)
            else:
                for names in re.findall(r"(?m)^  ([a-z][a-z0-9_/-]*)\s{2,}",
                                        parser.description or ""):
                    values.update(names.split("/"))
        if action is not None and action.dest in ("nodes", "noderange", "selector"):
            inventory = inventory_path()
            for n, word in enumerate(before[:-1]):
                if word in ("-i", "--inventory"):
                    inventory = before[n+1]
            try:
                inv = Inventory.from_file(inventory)
                values.update(inv.order)
                values.update(inv.groups)
            except (NodetoolsError, OSError, UnicodeError):
                pass
    return sorted(v for v in values if v.startswith(current))


def complete_words(args):
    try:
        index = int(args[0])
        for word in candidates(args[1:], index):
            print(word)
    except (ValueError, IndexError, OSError, NodetoolsError):
        pass
    return 0


def bash_script():
    import shutil
    launcher = Path(__file__).resolve().parents[2] / "nodetools"
    if not launcher.is_file():
        launcher = Path(shutil.which("nodetools") or "nodetools")
    command = shlex.join([sys.executable, str(launcher), "__complete"])
    from nodetools_runtime.commands.arguments import NODE_PROGRAMS
    names = set(NODE_PROGRAMS) | {"nodetools", "nodefw", "nodebmc", "nodetask",
                                  "nodefru", "nodeos"}
    bindings = []
    for name in sorted(names):
        bindings.extend((name, "./" + name, str(launcher.parent / name)))
    return (
        "# Bash completion for nodetools. Generated from the CLI definitions.\n"
        "_nodetools_complete() {\n"
        "    local candidate\n"
        "    COMPREPLY=()\n"
        "    while IFS= read -r candidate; do\n"
        "        COMPREPLY+=(\"$candidate\")\n"
        "    done < <(" + command
        + " \"$COMP_CWORD\" \"${COMP_WORDS[@]}\" 2>/dev/null)\n"
        "}\n"
        "complete -o bashdefault -o default -F _nodetools_complete "
        + shlex.join(bindings) + "\n"
        "complete -o default -W \"-n --node -f --file -x --debug --help --help-zh --help-full --help-full-zh Systems Chassis Managers\" ./rf\n"
    )


def _write_private(path, text):
    target = Path(path)
    fd, temporary = tempfile.mkstemp(prefix="."+target.name+".", dir=target.parent)
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)


def run(action):
    if action == "bash":
        print(bash_script(), end="")
        return 0
    target = Path.home() / ".local/share/nodetools/completion.bash"
    target.parent.mkdir(parents=True, exist_ok=True)
    _write_private(target, bash_script())
    profile = Path.home() / ".profile"
    marker = "# nodetools Bash completion"
    text = profile.read_text() if profile.exists() else ""
    if marker not in text:
        with profile.open("a") as handle:
            if text and not text.endswith("\n"):
                handle.write("\n")
            handle.write("\n" + marker + "\n")
            handle.write('[ -z "${BASH_VERSION:-}" ] || [ ! -r '
                         + shlex.quote(str(target)) + ' ] || . '
                         + shlex.quote(str(target)) + "\n")
    print("Installed Bash completion; future Bash login shells load it from ~/.profile.")
    print("Enable in this shell: source " + shlex.quote(str(target)))
    return 0
