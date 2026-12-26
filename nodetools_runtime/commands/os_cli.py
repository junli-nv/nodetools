"""Run operations through the selected nodes' operating systems."""

import argparse
import sys

from nodetools_runtime.commands import bmc_user_cli
from nodetools_runtime.commands.arguments import add_examples
from nodetools_runtime.commands.help_language import LocalizedArgumentParser

RESOURCES = {"bmc": bmc_user_cli}


class _ResourceParser(LocalizedArgumentParser):
    custom_full_help = True


def build_parser():
    parser = LocalizedArgumentParser(
        prog="nodeos", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-x", "--debug", action="store_true", help="show OS execution steps")
    parser.add_argument("nodes", metavar="HOSTS", help="node name or quoted host range")
    groups = parser.add_subparsers(dest="resource", metavar="RESOURCE", parser_class=_ResourceParser)
    children = {}
    for name, handler in RESOURCES.items():
        child = groups.add_parser(name, help=handler.__doc__)
        handler.configure_parser(child)
        children[name] = child
    add_examples(parser,
        "nodeos nvsw01 bmc listuser -x",
        "nodeos 'nvsw[01-09]' bmc adduser nvis 'ExamplePass123!'",
        "nodeos nvsw01 bmc moduser nvis 'NewExample123!'",
        "nodeos nvsw01 bmc deluser nvis",
    )
    return parser


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = build_parser()
    children = next(a.choices for a in parser._actions
                    if isinstance(a, argparse._SubParsersAction))
    if not argv:
        parser.print_help()
        return 0
    args = parser.parse_args(argv)
    if args.resource is None:
        parser.print_help()
        return 0
    handler = RESOURCES[args.resource]
    child = children[args.resource]
    handler.simple_action(args, child)
    return handler.execute(args, child)


if __name__ == "__main__":
    raise SystemExit(main())
