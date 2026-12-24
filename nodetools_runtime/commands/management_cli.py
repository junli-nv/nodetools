"""Command lines for BMC management, Redfish tasks and FRU serials."""

import argparse
from datetime import datetime

from nodetools_runtime.commands.help_language import LocalizedArgumentParser
from nodetools_runtime.commands import firmware_cli
from nodetools_runtime.commands.arguments import add_examples, add_timeout_options
from nodetools_runtime.subjects import management

DESCRIPTIONS = {
    "nodetask": "Read Redfish task states and progress.",
    "nodebmc": "Read BMC information and manage its clock, interfaces, accounts and reset actions.",
    "nodefru": "Read the system serial number.",
}


def datetime_with_zone(value):
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError:
        parsed = None
    if parsed is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("expected ISO 8601 time with offset, such as 2026-11-24T20:00:00+08:00")
    return parsed


def parser(prog):
    cli = LocalizedArgumentParser(
        prog=prog, description=DESCRIPTIONS[prog], formatter_class=argparse.RawDescriptionHelpFormatter
    )
    examples = {
        "nodetask": ("nodetask HGX654", "nodetask HGX654 1 --timeout 20 --node-timeout 60"),
        "nodebmc": ("nodebmc HGX654", "nodebmc HGX654 ipmi", "nodebmc HGX654 ipmi --set enable", "nodebmc HGX654 time --timeout 20", "nodebmc HGX654 reset", "nodebmc HGX654 time --set 2026-11-24T20:00:00+08:00"),
        "nodefru": ("nodefru 'HGX[650-654]'", "nodefru HGX654 --timeout 20 --node-timeout 60"),
    }[prog]
    cli.add_argument("nodes", metavar="NODE(S)")
    cli.add_argument("-i", "--inventory", help="inventory file")
    cli.add_argument("-x", "--debug", action="store_true", help="show transport diagnostics")
    cli.add_argument("--jobs", type=int, help=("parallel queries, IPMI and account operations (inventory jobs or 18)"
                                          if prog == "nodebmc" else "parallel node queries"))
    add_timeout_options(cli)
    if prog == "nodetask":
        cli.add_argument("--clear-all", action="store_true", help="clear the entire job queue on one supported node")
        cli.add_argument("--force", action="store_true", help="confirm --clear-all including running jobs")
        examples += ("nodetask dell01 --clear-all --dry-run", "nodetask dell01 --clear-all --force")
        cli.add_argument("task_id", metavar="TASK_ID", nargs="?", help="show task details")
        cli.add_argument("--task", help="show task details by ID")
        cli.add_argument("action", nargs="?", choices=("cancel",),
                         help="cancel a pending job by positional ID on supported devices")
        cli.add_argument("--dry-run", action="store_true", help="preview job cancellation without writing")
        examples += ("nodetask dell01 JID_123456 cancel --dry-run", "nodetask dell01 JID_123456 cancel")
    if prog == "nodebmc":
        cli.add_argument("action", nargs="?", choices=("info", "time", "reset", "ipmi", "account"), default="info",
                         help="info shows firmware and clock; time reads the clock; reset restarts the BMC; ipmi reads IPMI over LAN; account manages OEM out-of-band users")
        cli.add_argument("--set", help="time: ISO 8601 with offset (one node); ipmi: enable or disable (node ranges supported)")
        cli.add_argument("--manager-id", help="select one Redfish Manager resource")
        cli.add_argument("--reset-type", choices=("GracefulRestart", "ForceRestart"),
                         help="advertised Manager.Reset method")
        cli.add_argument("account_operation", nargs="?", metavar="OPERATION",
                         choices=("list", "add", "delete", "check", "role", "password"))
        cli.add_argument("account_name", nargs="?", metavar="ACCOUNT")
        cli.add_argument("account_value", nargs="?", metavar="VALUE")
        examples += (
            "nodebmc smc01 account list",
            "nodebmc smc01 account add operator 'NEW_PASSWORD'",
            "nodebmc smc01 account check operator 'NEW_PASSWORD'",
            "nodebmc smc01 account delete operator",
            "nodebmc dell01 account role 9 Administrator",
            "nodebmc dgx01 account add operator 'NEW_PASSWORD'",
            "nodebmc dgx01 account password operator 'NEW_PASSWORD'",
            "nodebmc dgx01 reset --manager-id HGX_BMC --reset-type ForceRestart",
        )
    add_examples(cli, *examples)
    return cli


def main(argv, prog):
    cli = parser(prog)
    if not argv:
        cli.print_help()
        return 0
    if prog == "nodebmc" and "account" not in argv and any(v in ("user", "adduser", "deluser", "moduser", "listuser", "checkuser") for v in argv):
        cli.error("BMC users through OS: nodeos HOSTS bmc adduser USERNAME PASSWORD")
    args = cli.parse_intermixed_args(argv) if prog == "nodebmc" else cli.parse_args(argv)
    if prog == "nodetask" and args.task_id is not None and args.task is not None:
        cli.error("specify TASK_ID or --task, not both")
    cancel = prog == "nodetask" and args.action == "cancel"
    clear = prog == "nodetask" and args.clear_all
    if clear:
        if "--clear-all" not in argv or (args.force and "--force" not in argv):
            cli.error("spell out --clear-all and --force")
        if args.task_id is not None or args.task is not None or args.action:
            cli.error("--clear-all cannot select a task")
        if args.force == args.dry_run:
            cli.error("--clear-all requires exactly one of --dry-run or --force")
    elif prog == "nodetask":
        if args.force:
            cli.error("--force requires --clear-all")
        if args.dry_run and not cancel:
            cli.error("--dry-run requires TASK_ID cancel or --clear-all")
    if prog == "nodebmc" and args.set is not None:
        if args.action == "time":
            try:
                args.set = datetime_with_zone(args.set)
            except argparse.ArgumentTypeError as exc:
                cli.error(str(exc))
        elif args.action == "ipmi":
            if args.set not in ("enable", "disable"):
                cli.error("ipmi --set requires enable or disable")
        else:
            cli.error("--set requires the time or ipmi action")

    if prog == "nodebmc":
        if args.reset_type and args.action != "reset":
            cli.error("--reset-type requires reset")
        if args.action == "account" and (args.manager_id or args.reset_type):
            cli.error("account does not select a Redfish Manager")
        if args.action != "account" and any((args.account_operation, args.account_name, args.account_value)):
            cli.error("account arguments require the account action")
        if args.action == "account":
            if args.set is not None:
                cli.error("account uses positional operation, account and value")
            operation = args.account_operation or "list"
            if operation in ("add", "check", "password") and (not args.account_name or args.account_value is None):
                cli.error("account add/check/password requires ACCOUNT PASSWORD")
            if operation == "delete" and (not args.account_name or args.account_value is not None):
                cli.error("account delete requires ACCOUNT")
            if operation == "list" and args.account_value is not None:
                cli.error("account list accepts an optional ACCOUNT")

    def run(device, args):
        if prog == "nodetask":
            if clear:
                from nodetools_runtime import oem
                return oem.for_device(device).clear_task_queue(device, args.dry_run)
            if cancel:
                from nodetools_runtime import oem
                return oem.for_device(device).cancel_task(device, args.task_id, args.dry_run)
            return firmware_cli.run(device, argparse.Namespace(action="status", task=args.task_id or args.task))
        if prog == "nodefru":
            return list(management.fru(device))
        if args.action == "account":
            from nodetools_runtime import oem
            adapter = oem.for_device(device)
            return adapter.bmc_account(device, args.account_operation or "list",
                                       args.account_name, args.account_value)
        if args.manager_id:
            device.vars["manager_id"] = args.manager_id
        return management.bmc(device, args.action, args.set, reset_type=args.reset_type)

    write = prog == "nodebmc" and (args.action == "reset" or args.set is not None)
    if prog == "nodebmc" and args.action == "account":
        write = (args.account_operation in ("add", "delete", "password")
                 or args.account_operation == "role" and args.account_value is not None)
    single = write and args.action not in ("account", "ipmi")
    if clear:
        single = True
    if clear or cancel:
        write = not args.dry_run
    return firmware_cli.run_selected(args, prog, run, single=single, write=write)
