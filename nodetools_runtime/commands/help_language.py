"""Chinese help for argparse entry points. Command syntax stays identical."""

import argparse
from contextlib import ExitStack

from nodetools_runtime.commands.help_zh import MESSAGES


def _translate(value, captions=None):
    if not value or value == argparse.SUPPRESS:
        return value

    def line_text(line):
        content = line.lstrip()
        translated = (captions or {}).get(content, MESSAGES.get(content))
        if translated is None and content.startswith("# "):
            translated = "# " + MESSAGES.get(content[2:], content[2:])
        if translated is None:
            role, _, subject = content.partition(" ")
            if role in ("compute", "nvswitch", "powershelf") and subject in MESSAGES:
                translated = MESSAGES[role] + MESSAGES[subject]
        return line[: len(line) - len(content)] + (translated if translated is not None else content)

    return "\n".join(line_text(line) for line in value.split("\n"))


class ChineseHelp(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        base = (
            argparse.RawDescriptionHelpFormatter
            if option_string == "--help-full-zh"
            else parser.formatter_class
        )

        class ChineseFormatter(base):
            def add_usage(self, usage, actions, groups, prefix=None):
                super().add_usage(usage, actions, groups, "用法：")

        def localize(stack, obj, attribute, replacement=None):
            original = getattr(obj, attribute)
            stack.callback(setattr, obj, attribute, original)
            setattr(obj, attribute, replacement if replacement is not None else _translate(original))

        with ExitStack() as stack:
            localize(stack, parser, "formatter_class", ChineseFormatter)
            localize(stack, parser, "description")
            epilog = getattr(parser, "full_epilog", parser.epilog) if option_string == "--help-full-zh" else parser.epilog
            localize(stack, parser, "epilog", _translate(epilog, getattr(parser, "help_captions", None)))
            if option_string == "--help-full-zh":
                for action, text in getattr(parser, "advanced_help", {}).items():
                    localize(stack, action, "help", text or "")
            for group in parser._action_groups:
                localize(stack, group, "title")
            for action in parser._actions:
                localize(stack, action, "help")
                if isinstance(action, argparse._SubParsersAction):
                    for choice in action._choices_actions:
                        localize(stack, choice, "help")
            parser.print_help()
        parser.exit()


class _FullHelpAction(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        formatter = parser.formatter_class
        try:
            parser.formatter_class = argparse.RawDescriptionHelpFormatter
            parser.print_help()
        finally:
            parser.formatter_class = formatter
        parser.exit()


class LocalizedArgumentParser(argparse.ArgumentParser):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.add_argument("--help-zh", action=ChineseHelp, nargs=0, help="show help in Chinese")

        self.add_argument("--help-full-zh", action=ChineseHelp, nargs=0, help="show full help in Chinese")
        if not getattr(self, "custom_full_help", False):
            self.add_argument("--help-full", action=_FullHelpAction, nargs=0,
                              help="show all options, including common options")
