"""iLO account deletion after local IPMI access has been revoked."""

import re
import requests

from nodetools_runtime.transport.redfish import Redfish


def delete(host, name, deadline):
    user = host.get("bmc_user") or host.get("bmc_username")
    if not user or name == user:
        raise ValueError("HPE deletion needs a separate BMC administrator account")
    client = Redfish(host.address, user, host.get("bmc_password"), timeout=5)
    client.set_deadline(deadline)
    base = "/redfish/v1/AccountService/Accounts"

    def read(path):
        status, body = client.get_raw(path)
        if status is None:
            raise ValueError("iLO account read failed; inspect before retry")
        return status, body

    try:
        status, body = read(base)
        members = body.get("Members") if isinstance(body, dict) else None
        if status != 200 or not isinstance(members, list) or len(members) > 64:
            raise ValueError("iLO account collection unavailable or invalid")
        if body.get("Members@odata.count", len(members)) != len(members):
            raise ValueError("incomplete iLO account collection")
        if body.get("Members@odata.nextLink"):
            raise ValueError("iLO account pagination needs validation before deletion")
        matches, seen = [], set()
        for member in members:
            path = member.get("@odata.id") if isinstance(member, dict) else None
            path = path.rstrip("/") if isinstance(path, str) else ""
            if not re.fullmatch(base + r"/[A-Za-z0-9_-]+", path) or path in seen:
                raise ValueError("invalid or duplicate iLO account resource")
            seen.add(path)
            status, account = read(path)
            if status != 200 or not isinstance(account, dict):
                raise ValueError("iLO account resource unreadable")
            if account.get("UserName") == name:
                matches.append(path)
        if not matches:
            return "already absent"
        if len(matches) != 1:
            raise ValueError("ambiguous iLO account username")
        path, = matches
        status, account = read(path)
        if status != 200 or account.get("UserName") != name:
            raise ValueError("iLO account identity changed before deletion")
        etag = getattr(client, "_etags", {}).get(client.url(path))
        headers = {"If-Match": etag} if etag else {}
        client._session.close()
        if client._expired():
            raise ValueError("node deadline exceeded before iLO account deletion")
        status = None
        try:
            response = client._session.delete(
                client.url(path), timeout=client._timeout(), allow_redirects=False, headers=headers)
            status = response.status_code
        except requests.RequestException:
            client._session.close()
        readback, _ = read(path)
        if readback not in (404, 410):
            raise ValueError("iLO account deletion not confirmed; inspect before retry "
                             "(DELETE HTTP {}, readback HTTP {})".format(status, readback))
        return "deleted; HTTP {}".format(readback)
    finally:
        client.close()
