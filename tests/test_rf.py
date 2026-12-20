import io
import json
from pathlib import Path
import subprocess
from unittest import TestCase, mock

import requests

from nodetools_runtime.commands import rf


class TestRF(TestCase):
    def test_live_sources(self):
        env = dict(bmc_ip="192.0.2.1", bmc_username="admin", bmc_password="example",
                   NODETOOLS_INVENTORY="inventory.example.ini")
        response = requests.Response()
        response.status_code = 200
        response._content = b'{"rows":[0,null,0,1]}'
        for args, target in [([], "192.0.2.1/redfish/v1"),
                             (["-n", "dl380-01", "Systems"], "192.0.2.11/redfish/v1/Systems")]:
            with mock.patch.dict("os.environ", env), mock.patch.object(
                    requests.Session, "get", autospec=True, return_value=response) as get, \
                    mock.patch("sys.stdout", new_callable=io.StringIO) as out, \
                    mock.patch("sys.stderr", new_callable=io.StringIO) as err:
                self.assertEqual(rf.main(["-x"] + args), 0, err.getvalue())
                self.assertEqual(json.loads(out.getvalue()), response.json())
                self.assertIn("curl", err.getvalue())
                self.assertNotIn("admin:example", err.getvalue())
                get.assert_called_once()
                session, url = get.call_args.args
                self.assertEqual(url, "https://" + target)
                self.assertEqual(session.auth == ("admin", "example"), not args)
                self.assertFalse(get.call_args.kwargs["allow_redirects"])

    def test_paths(self):
        path = "/redfish/v1/Chassis?$expand=."
        self.assertEqual(rf.resource(path), path)
        self.assertEqual(rf.resource("Chassis?$expand=."), path)
        for value in ["https://elsewhere/", "//elsewhere", "../foo", "/other", "%2e%2e/foo"]:
            with self.assertRaises(rf.NodetoolsError):
                rf.resource(value)

    def test_offline(self):
        f = next(Path("docs/hardware/smc/hgx").glob("*/redfish-archives/*active.redfish.json.gz"))
        result = subprocess.run(["./rf", "-f", str(f), "Chassis/1/Power"], capture_output=True, check=True)
        self.assertEqual(len(json.loads(result.stdout)["PowerSupplies"]), 6)
        for args in [["-f", str(f), "Chassis/missing"], ["-n", "node", "-f", str(f)]]:
            result = subprocess.run(["./rf"] + args, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
            self.assertTrue(result.stderr)
