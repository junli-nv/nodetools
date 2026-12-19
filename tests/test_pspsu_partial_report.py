import unittest

from nodetools_runtime.caps.psu import _supply_reading
from nodetools_runtime.core.report import render


class ShelfReportTest(unittest.TestCase):
    def setUp(self):
        self.result = dict(name="s", cap="psu", role="powershelf",
                           error="incomplete psu data", psu_slot_count=3,
                           readings=[dict(id="2", health="Critical", value="in=0W"),
                                     dict(id="0", health="OK", value="in=5W", input_watts=5)])

    def test_partial(self):
        lines = ["s: 0,OK,in=5W", "s: 1,NA,NA", "s: 2,Critical,in=0W"]
        self.assertEqual(render([self.result]), lines)
        self.assertEqual(render([self.result], errors_only=True), lines[1:])
        self.assertIn("Power Supply 1", render([self.result], details=True)[1])
        self.assertTrue(self.result["error"])
        self.assertEqual(len(self.result["readings"]), 2)

    def test_empty(self):
        self.result["readings"] = []
        self.assertEqual(render([self.result]), [f"s: {i},NA,NA" for i in range(3)])

    def test_ambiguous(self):
        for ident in ("2", "unknown"):
            self.result["readings"][1]["id"] = ident
            self.assertEqual(render([self.result]), ["s: ERROR incomplete psu data"])

    def test_auth(self):
        self.assertEqual(render([dict(name="s", cap="psu", readings=[], error="HTTP 401")]),
                         ["s: ERROR HTTP 401"])

    def test_missing_power(self):
        for value in (None, False, float("nan"), "NA"):
            with self.subTest(value=value):
                self.result["readings"] = [
                    _supply_reading(None, dict(Id=str(i), Status={"Health": health},
                                               PowerInputWatts=watts))
                    for i, (health, watts) in enumerate([
                        ("OK", 0), ("OK", value), ("Critical", None)])]
                lines = ["s: 0,OK,in=0W", "s: 1,OK,NA", "s: 2,Critical,NA"]
                self.assertEqual(render([self.result]), lines)
                self.assertEqual(render([self.result], errors_only=True), lines[1:])
                details = render([self.result], errors_only=True, details=True)
                self.assertEqual(len(details), 2)
                self.assertTrue(details[0].endswith(",OK,NA,NA"))

    def test_output_only_and_missing_slot(self):
        self.result["readings"][1] = _supply_reading(
            None, dict(Id="0", Status={"Health": "OK"}, LastPowerOutputWatts=4))
        self.assertEqual(render([self.result], errors_only=True),
                         ["s: 0,OK,out=4W", "s: 1,NA,NA", "s: 2,Critical,in=0W"])
