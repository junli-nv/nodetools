from types import SimpleNamespace

import pytest
import requests

from nodetools_runtime.core.inventory import Host
from nodetools_runtime.oem.vendors.hpe.generic import accounts as hpe_accounts


@pytest.mark.parametrize("mode", ["ok", "lost_response", "still_exists", "duplicate", "external"])
def test_delete_requires_unique_identity_and_confirmed_absence(monkeypatch, mode):
    base = "/redfish/v1/AccountService/Accounts"
    writes, closes = [], []
    class RF:
        def __init__(self, *args, **kwargs):
            self._session = self
            self.deleted = False
        def set_deadline(self, deadline):
            pass
        def get_raw(self, path):
            if path == base:
                paths = [base + "/2", base + "/3"]
                if mode == "external":
                    paths[1] = "https://other.test/accounts/3"
                return 200, {"Members": [{"@odata.id": p} for p in paths]}
            if self.deleted and path.endswith("/3") and mode != "still_exists":
                return 404, {}
            return 200, {"UserName": "test-user" if path.endswith("/3") or mode == "duplicate" else "admin"}
        def close(self):
            closes.append(True)
        def _expired(self):
            return False
        def _timeout(self):
            return (3, 5)
        def url(self, path):
            return "https://bmc.test" + path
        def delete(self, url, **kwargs):
            writes.append(url)
            self.deleted = True
            assert closes and kwargs["allow_redirects"] is False
            if mode == "lost_response":
                raise requests.ConnectionError("private diagnostic")
            return SimpleNamespace(status_code=200)
    monkeypatch.setattr(hpe_accounts, "Redfish", RF)
    host = Host("host", "bmc.test", {"bmc_username": "admin", "bmc_password": "secret"})
    if mode in ("still_exists", "duplicate", "external"):
        with pytest.raises(ValueError):
            hpe_accounts.delete(host, "test-user", 100)
    else:
        assert "deleted" in hpe_accounts.delete(host, "test-user", 100)
    assert len(writes) == (0 if mode in ("duplicate", "external") else 1)


def test_authenticated_account_is_protected_before_connect(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("must not open a transport")
    monkeypatch.setattr(hpe_accounts, "Redfish", forbidden)
    host = Host("host", "bmc.test", {"bmc_username": "admin"})
    with pytest.raises(ValueError):
        hpe_accounts.delete(host, "admin", 100)
