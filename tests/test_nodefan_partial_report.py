import unittest
from nodetools_runtime.core.report import render


class NodeFanTest(unittest.TestCase):
    def test_missing_offline_and_zero(self):
        result = dict(name="n", role="compute", cap="fan", error="incomplete fan data",
                      fan_units=dict(a="RPM", b="RPM", c="RPM", d="RPM", pwm="%"),
                      readings=[
                          dict(id="d", value=1234.5, health="OK", unit="RPM"),
                          dict(id="c", value="NA", health="OK", unit="RPM", state="UnavailableOffline"),
                          dict(id="a", value=0, health="OK", unit="RPM"),
                          dict(id="pwm", value=0, health="OK", unit="%")])
        self.assertEqual(render([result], fan_speeds=True), ["n: 0,NA,NA,1235"])
        self.assertIn("UnavailableOffline", render([result], details=True)[2])
        self.assertEqual(len(render([result], errors_only=True)), 2)
        self.assertEqual(result["readings"][0]["value"], 1234.5)
        result["readings"].append(result["readings"][0])
        self.assertIn("ERROR", render([result], fan_speeds=True)[0])

    def test_transport(self):
        for error in ("HTTP 401", "timeout"):
            result = dict(name="n", role="compute", cap="fan", error=error, readings=[])
            self.assertEqual(render([result], fan_speeds=True), ["n: ERROR " + error])
