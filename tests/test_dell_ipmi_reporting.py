import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from nodetools_runtime.oem.vendors.dell.hgx.accounts import account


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

    def test_role_requires_explicit_id(self):
        from nodetools_runtime.errors import NodetoolsError
        adapter = Mock()
        with self.assertRaises(NodetoolsError):
            account(adapter, self.d, "role", value="Administrator")
        adapter._racadm.assert_not_called()
