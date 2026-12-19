"""Public command dispatch."""

import os
import sys
from nodetools_runtime.commands.arguments import INFO_COMMANDS, NODE_PROGRAMS, SENSOR_COMMANDS, normalize_command, parse_args
from nodetools_runtime.config import VERSION
from nodetools_runtime.core.diagnostics import debug
from nodetools_runtime.errors import NodetoolsError
from nodetools_runtime.core.inventory import Inventory
from nodetools_runtime.commands.context import Options, _apply_defaults, _inventory_path, _role_hosts


from nodetools_runtime.commands import hosts, operations

# These commands have useful behavior with no arguments.
_BARE_COMMANDS = ("nodelist", "bak")


def main(argv=None):
    management_commands = ("nodetask", "nodebmc", "nodefru")
    if argv is None:
        argv = sys.argv[1:]
        program = os.path.basename(sys.argv[0])
        if program == "nodefw" or program in management_commands or program in NODE_PROGRAMS:
            argv = [program] + list(argv)
    if argv and argv[0] == "__complete":
        from nodetools_runtime.commands.completion import complete_words
        return complete_words(argv[1:])
    if argv and argv[0] == "nodeos":
        from nodetools_runtime.commands import os_cli
        return os_cli.main(argv[1:])
    if argv and argv[0] == "nodefw":
        from nodetools_runtime.commands import firmware_cli

        return firmware_cli.main(argv[1:], "nodefw")
    if argv and argv[0] in management_commands:
        from nodetools_runtime.commands import management_cli

        return management_cli.main(argv[1:], argv[0])
    policy_help = (len(argv) >= 4 and argv[0] == "nodepsu" and argv[-2] == "policy"
                   and argv[-1] in ("-h", "--help", "--help-zh"))
    args = parse_args(argv[:-1] if policy_help else argv)
    args.policy_help = argv[-1] if policy_help else False
    if getattr(args, "version", False) and not args.command:
        print("nodetools {}".format(VERSION))
        return 0
    if not args.command:
        parse_args(["--help"])
        return 2
    command = normalize_command(args.command)
    if len(argv) == 1 and command not in _BARE_COMMANDS:
        # Bare call: show this command's help and exit 0 (help, not an error).
        try:
            parse_args([args.command, "--help"])
        except SystemExit:
            pass
        return 0
    if getattr(args, "debug", False):
        debug(True, "nodetools", "command={}".format(command))
        if command not in ("bak", "redfish", "completion") and (command != "inventory" or args.inventory_command == "show"):
            debug(True, "inventory", "load {!r}".format(_inventory_path(getattr(args, "inventory", None))))
    try:
        if command == "completion":
            from nodetools_runtime.commands.completion import run
            return run(args.action)
        if command == "inventory":
            return hosts._cmd_inventory(args)
        if command == "nodelist":
            return hosts._cmd_list(args)
        if command == "nodeping":
            return hosts._cmd_ping(args)
        if command == "nodealive":
            return hosts._cmd_alive(args)
        if command == "bak":
            return hosts._cmd_bak(args)
        if command == "redfish":
            from nodetools_runtime.commands import redfish_cli

            if args.snapshot_command == "dump":
                return redfish_cli.dump(args)
            return redfish_cli.replay(args)
        if command == "scan":
            return hosts._cmd_scan(args)
        if command == "nodeconsole":
            return operations._cmd_console(args)
        if command == "nodemon":
            return operations._cmd_monitor(args)
        if command in ("nvswhc", "nvswuphy"):
            from nodetools_runtime.commands import switch_cli
            inv = Inventory.from_file(_inventory_path(args.inventory))
            options = Options(args)
            _apply_defaults(options, inv, args)
            return switch_cli.run(args, options, _role_hosts(args, inv, "nvswitch"))
        if command in INFO_COMMANDS:
            return operations._cmd_info(args)
        if command in SENSOR_COMMANDS:
            return operations._cmd_sensor(args)
        print("nodetools: unknown command {!r}".format(args.command), file=sys.stderr)
        return 2
    except NodetoolsError as exc:
        print("nodetools: {}".format(exc), file=sys.stderr)
        return 1
