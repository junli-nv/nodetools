"""Shared helpers for the info subjects.

Info subjects emit verbatim ``<node>: <payload>`` lines that mirror the legacy
``node*`` / ``nvsw*`` / ``ps*`` scripts, so the helpers here only fetch data and
format it; they never assume a hardcoded collection layout beyond what the
original scripts used.
"""

import json
import re
from urllib.parse import urlsplit

from ..errors import CapUnsupported, TransportError, TransportTimeout


SYSTEMS = "/redfish/v1/Systems"
_SYSTEM_PATH = re.compile(re.escape(SYSTEMS) + r"/[A-Za-z0-9_.~-]+")


def system_path(device, system_id=None):
    if system_id:
        path = SYSTEMS + "/" + system_id
    else:
        systems = resource(device, SYSTEMS, required=True)
        paths = member_ids(systems)
        if len(paths) != 1:
            raise CapUnsupported("expected one Redfish system; configure system_id")
        path = paths[0]
    if not _SYSTEM_PATH.fullmatch(path) or path.rsplit("/", 1)[-1] in (".", ".."):
        raise CapUnsupported("invalid Redfish system path")
    return path


def require_ipmi(device, options, *, write):
    if not device.ipmi:
        raise CapUnsupported("ipmitool unavailable")
    if write and (device.vars.get("system_id")
                  or device.address in getattr(options, "shared_bmc_addresses", ())):
        raise CapUnsupported("IPMI cannot target a specific system on this BMC; use --backend redfish")
    return device.ipmi


def resource(device, path, required=False):
    """GET a single Redfish resource, returning ``{}`` unless ``required``.

    A Redfish error body is a JSON object too, so it must be treated as absent.
    """
    data = device.redfish.get(path)
    if isinstance(data, dict) and "error" not in data:
        return data
    if required:
        reason = getattr(device.redfish, "timeout_reason", None)
        if reason:
            raise TransportTimeout("{} {}".format(reason, path))
        raise TransportError("no data at {}".format(path))
    return {}


def member_ids(collection):
    out = []
    if isinstance(collection, dict) and isinstance(collection.get("Members"), list):
        for member in collection["Members"]:
            oid = member.get("@odata.id") if isinstance(member, dict) else None
            if oid:
                out.append(oid)
    return out


def paged_members(device, path, size, expand=False):
    """Fetch a complete collection using bounded numeric pages."""
    query = ("$expand=.&" if expand else "") + f"$top={size}"
    result = []
    seen = set()
    total = None
    while True:
        offset = len(result)
        page = f"{path}?{query}" + (f"&$skip={offset}" if offset else "")
        data = resource(device, page, required=bool(offset))
        members = data.get("Members")
        if not isinstance(members, list):
            if not offset:
                return None
            raise TransportError(f"invalid collection page at {page}")
        count = data.get("Members@odata.count")
        if isinstance(count, int) and count >= 0:
            if total is not None and count != total:
                raise TransportError(f"collection count changed at {path}; retry")
            total = count
        for member in members:
            key = (member.get("@odata.id") or member.get("Id")) if isinstance(member, dict) else None
            if not isinstance(key, str) or key in seen:
                raise TransportError(f"invalid or repeated collection member at {page}")
            seen.add(key)
        result.extend(members)
        if total is not None:
            if len(result) == total:
                return result
            if not members or len(result) > total:
                raise TransportError(f"incomplete collection at {path}")
        elif not data.get("Members@odata.nextLink") and len(members) < size:
            return result
        elif not members:
            raise TransportError(f"empty collection page at {page}")


def entries(device, path, page_size=None, *, require_members=False):
    """Detail dicts for every member of an event-log style collection.

    The legacy scripts read ``.Members[]`` directly, which only works when the
    collection inlines its entries. When a vendor returns references instead,
    the member is fetched so output is the same either way.
    """
    members = paged_members(device, path, page_size) if page_size and not require_members else None
    if members is None:
        members = collection_members(path, lambda uri: resource(device, uri, required=True))
    out = []
    for member in members:
        if isinstance(member, dict) and len(member) > 1:
            out.append(member)
            continue
        oid = member.get("@odata.id") if isinstance(member, dict) else None
        if require_members:
            from .boot_nics import local_link
            if not local_link(oid) or oid.rsplit("/", 1)[0] != path:
                raise TransportError("invalid event log member at " + path)
            out.append(resource(device, oid, required=True))
        elif oid:
            out.append(resource(device, oid, required=True))
        else:
            out.append(member)
    return out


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
        page = data.get("Members@odata.nextLink") or data.get("@odata.nextLink")
        if page:
            if not rows or not isinstance(page, str):
                raise TransportError("invalid collection page link at " + base)
            if page.startswith("?"):
                page = base + page
            if not page.startswith(base + "?") or "#" in page or not urlsplit(page).query:
                raise TransportError("invalid collection page link at " + base)
    if total is not None and size != total:
        raise TransportError("incomplete collection at " + base)


def log_lines(device, path, sep=" ", page_size=None, *, require_members=False):
    """``Created<sep>Severity<sep>Message`` lines, sorted like the scripts."""
    rows = []
    for entry in entries(device, path, page_size, require_members=require_members):
        rows.append(
            "{}{}{}{}{}".format(
                entry.get("Created", ""),
                sep,
                entry.get("Severity", ""),
                sep,
                entry.get("Message", ""),
            )
        )
    rows.sort()
    return rows


def column_t(rows):
    """Pad cells like ``column -t`` (align each column to its widest cell)."""
    rows = [[str(cell) for cell in row] for row in rows]
    if not rows:
        return []
    widths = [0] * max(len(row) for row in rows)
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    return [
        "  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)).rstrip()
        for row in rows
    ]


def jq(value):
    """Mimic ``jq '.'`` default output for a scalar/object (JSON, quoted str)."""
    return json.dumps(value)


def jq_out(body):
    """Mimic ``curl ... | jq`` for a POST body: JSON, or nothing if not JSON."""
    if isinstance(body, (dict, list)):
        return json.dumps(body)
    return ""


def post(device, path, body=None):
    return device.redfish.post(path, body if body is not None else {})


def patch(device, path, body, etag_source=None):
    if etag_source:
        return device.redfish.patch(path, body, etag_source=etag_source)
    return device.redfish.patch(path, body)


def body_text(body):
    """Raw text of a POST response for scripts that pipe straight to ``echo``."""
    if isinstance(body, str):
        return body.strip()
    if isinstance(body, (dict, list)):
        return json.dumps(body)
    return ""


def require_write_success(path, result):
    status, body = result
    if not 200 <= status < 300 or (isinstance(body, dict) and "error" in body):
        raise TransportError("Redfish write failed at {} (HTTP {})".format(path, status))
    return body


def action_target(resource, action, parent):
    descriptor = (resource.get("Actions") or {}).get("#" + action) or {}
    target = descriptor.get("target")
    if not isinstance(target, str) or not target.startswith(parent.rstrip("/") + "/"):
        raise CapUnsupported("Redfish did not advertise {} under {}".format(action, parent))
    return target, descriptor


def reset_system(device, system, data, preferred):
    target, descriptor = action_target(data, "ComputerSystem.Reset", system)
    allowable = descriptor.get("ResetType@Redfish.AllowableValues")
    info = descriptor.get("@Redfish.ActionInfo")
    if allowable is None and isinstance(info, str) and info.startswith(system + "/"):
        parameters = resource(device, info, required=True).get("Parameters") or []
        allowable = next((p.get("AllowableValues") for p in parameters if p.get("Name") == "ResetType"), None)
    chosen = next((value for value in preferred if value in (allowable or [])), None)
    if chosen is None:
        raise CapUnsupported("Redfish did not advertise reset type {}".format("/".join(preferred)))
    require_write_success(target, post(device, target, {"ResetType": chosen}))
    return chosen


def patch_and_confirm(device, path, changes, confirmed, *, inspect_command):
    """Submit once. Poll an advertised task and fresh state within the node budget."""
    import re
    import time
    from ..errors import AuthError

    rf = device.redfish
    task = None
    hint = f"check {inspect_command} before retrying"
    try:
        reply = patch(device, path, {"Attributes": changes})
    except AuthError:
        raise
    except TransportError as exc:
        if getattr(exc, "abort_node", False):
            raise
        hint = "PATCH response lost, " + hint
    else:
        require_write_success(path, reply)
        status, body = reply
        if status == 202:
            task = (body.get("@odata.id") if isinstance(body, dict) else None) or getattr(rf, "patch_location", None)
            if not isinstance(task, str) or not re.fullmatch(
                    r"/redfish/v1/(?:TaskService/(?:Tasks|TaskMonitors)|JobService/Jobs|Managers/[\w.-]+/Jobs)/[\w.-]+", task
            ) or task.rsplit("/", 1)[1] in (".", ".."):
                raise TransportError("accepted without a verified task URI, " + hint)

    for attempt in range(25):
        if task:
            code, data = rf.get_raw(task, follow_redirects=False)
            if code not in (200, 202, 204) or (isinstance(data, dict) and "error" in data):
                raise TransportError("cannot confirm asynchronous task, " + hint)
            data = data if isinstance(data, dict) else {}
            state = data.get("TaskState") or data.get("JobState")
            if state in ("Exception", "Killed", "Cancelled", "Canceled", "Failed", "Interrupted", "CompletedWithErrors") or data.get("TaskStatus") == "Critical":
                raise TransportError("asynchronous task failed, " + hint)
            if state == "Completed" or ("/TaskMonitors/" in task and code in (200, 204) and not state):
                task = None
        if not task and confirmed():
            return
        if attempt == 24:
            break
        seconds = getattr(rf, "remaining_seconds", lambda: None)()
        if isinstance(seconds, (float, int)) and seconds <= 5:
            break
        time.sleep(5)
    raise TransportError(("task still pending, " if task else "configuration not confirmed, ") + hint)
