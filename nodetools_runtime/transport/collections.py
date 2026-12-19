"""Ordered Redfish collection traversal. Never follow a cursor to a different resource."""
from urllib.parse import urlsplit

from ..errors import TransportError


def next_page(data, base):
    page = data.get("Members@odata.nextLink") or data.get("@odata.nextLink")
    if not page:
        return None
    if not data.get("Members") or not isinstance(page, str):
        raise TransportError("invalid collection page link at " + base)
    if page.startswith("?"):
        page = base + page
    if not page.startswith(base + "?") or "#" in page or not urlsplit(page).query:
        raise TransportError("invalid collection page link at " + base)
    return page


def collection_members(path, fetch, *, first=None):
    """Follow server cursors in order, without deduplicating data fields."""
    base = path.partition("?")[0]
    page = path
    pages = set()
    identities = set()
    total = None
    size = 0
    while page:
        if page in pages:
            raise TransportError("repeated collection page at " + base)
        data = first if not pages and first is not None else fetch(page)
        pages.add(page)
        if not isinstance(data, dict) or "error" in data or not isinstance(data.get("Members"), list):
            raise TransportError("invalid collection at " + page)
        count = data.get("Members@odata.count")
        if count is not None:
            if type(count) is not int or count < 0 or (total is not None and total != count):
                raise TransportError("invalid or changed collection count at " + base)
            total = count
        rows = data["Members"]
        for row in rows:
            if not isinstance(row, dict) or not row:
                raise TransportError("invalid collection member at " + page)
            key = row.get("@odata.id")
            if key is not None:
                if not isinstance(key, str) or not key or key in identities:
                    raise TransportError("invalid or repeated collection member at " + page)
                identities.add(key)
            size += 1
            yield row
        page = next_page(data, base)
    if total is not None and size != total:
        raise TransportError("incomplete collection at " + base)
