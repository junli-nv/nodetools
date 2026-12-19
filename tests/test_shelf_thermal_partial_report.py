import unittest

from nodetools_runtime.core.report import render


class ShelfThermalTest(unittest.TestCase):
    def result(self, cap):
        unit = "RPM" if cap == "fan" else "Cel"
        return dict(name="s", role="powershelf", cap=cap, error="incomplete",
                    shelf_units={"a": unit, "b": unit, "c": unit},
                    readings=[dict(id="c", name="C", value=None, health="OK", unit=unit),
                              dict(id="a", name="A", value=0, health="OK", unit=unit)])

    def test_missing_and_null(self):
        for cap, zero, missing in [("fan", "A,0,OK", "C,NA,OK"),
                                   ("temp", "A,OK,0", "C,OK,NA")]:
            result = self.result(cap)
            lines = ["s: a," + zero, "s: b,NA,NA,NA", "s: c," + missing]
            self.assertEqual(render([result]), lines)
            self.assertEqual(render([result], errors_only=True), lines[1:])
            self.assertIsNone(result["readings"][0]["value"])
            self.assertEqual(render([result], summary=True), ["s: ERROR incomplete"])

    def test_invalid_layout(self):
        for change in ({"id": "a"}, {"id": "unknown"}, {"unit": "%"}):
            result = self.result("fan")
            result["readings"][0].update(change)
            self.assertEqual(render([result]), ["s: ERROR incomplete"])

    def test_critical(self):
        result = self.result("temp")
        result["readings"][0].update(value=float("nan"), health="Critical")
        self.assertIn("s: c,C,Critical,NA", render([result], errors_only=True))
