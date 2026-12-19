import time
import unittest
from unittest.mock import patch

from nodetools_runtime.commands import switch_cli as cli
from nodetools_runtime.core import switch_probe as probe
from nodetools_runtime.commands.arguments import parse_args


class SwitchOps(unittest.TestCase):
    def test_options(self):
        args = parse_args(["nvswuphy", "sw01", "enable", "--dry-run"])
        self.assertTrue(args.dry_run)
        self.assertEqual(parse_args(["nvswuphy", "sw01"]).action, "status")
        self.assertEqual(cli.window("24h"), 86400)

    def test_read_only(self):
        with patch.object(probe, "execute") as run:
            for mode, preview in [("enabled", False), ("disabled", True), ("unknown", False)]:
                result = probe.enable({"acp1": mode}, preview, time.monotonic()+90, 5)
                self.assertEqual("error" in result, mode == "unknown")
            run.assert_not_called()

    def test_apply(self):
        states = dict(acp1="disabled", acp2="disabled", acp3="enabled", acp4="disabled")
        with patch.object(probe, "execute", return_value="") as run, patch.object(
                probe, "modes", return_value={k: "enabled" for k in states}):
            result = probe.enable(states, False, time.monotonic()+90, 5)
            self.assertTrue(result["verified"])
            commands = [c.args[0] for c in run.call_args_list]
            self.assertIn("acp1-2,acp4", commands[1])
            self.assertEqual(commands[2:], [["nv","config","apply","-y"], ["nv","config","save"]])

    def test_failures(self):
        for replies in [["pending"], [None], ["", None], ["", "", None],
                        ["", "", "", None], ["", "", "", ""]]:
            with patch.object(probe, "execute", side_effect=replies), patch.object(
                    probe, "modes", return_value={"acp1": "disabled"}):
                result = probe.enable({"acp1": "disabled"}, False, time.monotonic()+90, 5)
                self.assertIn("error", result)
                self.assertFalse(result["verified"])

    def test_inventory_gap(self):
        with patch.object(probe, "show", return_value={"acp1": {}, "acp3": {}}), patch.object(
                probe, "enable") as write:
            data = probe.collect(["uphy"], 60, 30, 5, "enable", False)
            write.assert_not_called()
            self.assertEqual(cli.summarize(data)[0], "ERROR")

    def test_unknown_not_disabled(self):
        data = dict(Health="OK", UPHY=dict(acp1="enabled", acp2="unknown"), IB_TIMEOUT=None)
        level, fields, _ = cli.summarize(data)
        self.assertEqual((level, fields["Disabled"], fields["Unknown"]), ("UNKNOWN", 0, 1))
        self.assertEqual(fields["IB_TIMEOUT"], "NA")
        self.assertEqual(fields["Health"], "OK")
