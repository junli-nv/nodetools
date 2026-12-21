import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from nodetools_runtime.errors import TransportError
from nodetools_runtime.oem.base import Oem
from nodetools_runtime.oem.vendors.dell.hgx import Dell
from nodetools_runtime.oem.vendors.dell.hgx.accounts import account
from nodetools_runtime.subjects import management as m


class Reporting(unittest.TestCase):
    def setUp(self):
        self.d = SimpleNamespace(name="gpu01", role="compute", redfish=Mock(), ipmi=Mock(),
                                 vars={"platform": "hgx", "oem": "dell"})

    def test_accounts(self):
        self.d.redfish.get.return_value = {"Attributes": {
            "Users.2.UserName": "root", "Users.2.Password": "hidden",
            "Users.2.IpmiLanPrivilege": "Administrator", "Users.9.UserName": ""}}
        rows = account(None, self.d, "list")
        self.assertEqual(len(rows), 1)
        self.assertIn("account=2 user=root", rows[0])
        self.assertIn("IpmiLanPrivilege=Administrator", rows[0])
        self.assertNotIn("hidden", rows[0])
        self.assertIn("user=<empty>", account(None, self.d, "list", "9")[0])

    def test_failed_verification(self):
        manager = "/redfish/v1/Managers/iDRAC.Embedded.1"
        system = "/redfish/v1/Systems/System.Embedded.1"
        resources = [{"ManagerType": "BMC", "Links": {"ManagerForServers": [{"@odata.id": system}]}},
                     {"Links": {"ManagedBy": [{"@odata.id": manager}]}}]
        self.d.ipmi.power.side_effect = TransportError("RMCP+ session failed")
        with patch.object(m, "ipmi_state", return_value=(manager, True)), \
                patch.object(m.common, "resource", side_effect=resources), \
                patch("nodetools_runtime.oem.for_device") as factory:
            factory.return_value = Dell()
            factory.return_value.set_ipmi_lan = Mock(return_value="SOL Enabled (unchanged)")
            with self.assertRaises(TransportError) as err:
                m.ipmi_lan(self.d, "enable")
        for part in ("IPMI over LAN Enabled", "SOL Enabled", "RMCP+", "gpu01 status --backend redfish"):
            self.assertIn(part, str(err.exception))

    def test_default_keeps_original_error(self):
        self.d.ipmi.power.side_effect = TransportError("session failed")
        with self.assertRaisesRegex(TransportError, "^session failed$"):
            Oem.verify_ipmi_lan(None, self.d, "Enabled", None)
        self.d.ipmi.power.assert_called_once_with("status")
