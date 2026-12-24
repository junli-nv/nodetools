"""Virtual media actions use the selected adapter and its declared protocols."""

from urllib.parse import urlsplit

from requests.exceptions import ReadTimeout

from nodetools_runtime.core.diagnostics import debug_connection
from ..errors import CapUnsupported, NodetoolsError, TransportError
from . import common


class DiagnosticReport(list):
    def __init__(self, lines, failed=False):
        super().__init__(lines)
        self.error = "media diagnosis found failures or unverified required checks" if failed else None


def image_source(options, *schemes):
    """Return the explicit URL and its parsed components."""
    image = getattr(options, "image", None)
    if not image:
        raise NodetoolsError("nodevm requires an explicit image URL for this action")
    allowed = schemes or ("smb", "cifs", "nfs", "http", "https")
    try:
        parsed = urlsplit(image)
        host = parsed.hostname
        parsed.port
    except ValueError:
        raise NodetoolsError("invalid image URL") from None
    if (
        parsed.scheme not in allowed or not host or parsed.path in ("", "/")
        or parsed.username is not None or parsed.password is not None
        or parsed.fragment or any(char.isspace() for char in image)
    ):
        raise NodetoolsError("image URL must use {} with a host and path".format("/".join(allowed)))
    return image, parsed


def mounted_slot(device, path, image, mismatch):
    """Resolve one target before issuing any detach request."""
    coll = common.resource(device, path, required=True)
    members = coll.get("Members")
    ids = list(common.member_ids(coll))
    if (not isinstance(members, list) or coll.get("Members@odata.nextLink")
            or len(ids) != len(members) or coll.get("Members@odata.count", len(ids)) != len(ids)
            or len(set(ids)) != len(ids)):
        raise CapUnsupported("Incomplete virtual media inventory")
    matches = []
    for oid in ids:
        parent, _, name = oid.rpartition("/")
        if parent != path or not name or not name.replace("-", "").replace("_", "").isalnum():
            raise CapUnsupported("Invalid virtual media slot")
        row = common.resource(device, oid, required=True)
        mounted = row.get("Image")
        if mounted in (None, "", "null"):
            if row.get("Inserted") is not False or row.get("ImageName"):
                raise CapUnsupported("Cannot identify mounted image")
            continue
        if not image or mounted == image:
            matches.append((oid, mounted))
    if len(matches) > 1:
        raise CapUnsupported("Multiple media match. Specify a unique image URL")
    if image and not matches:
        raise CapUnsupported(mismatch)
    return matches[0] if matches else None


def post(device, path, body):
    if getattr(getattr(device, "options", None), "debug", False) and body.get("Image"):
        source = urlsplit(body["Image"])
        debug_connection(True, "media:" + device.name, source.scheme.upper(), source.netloc,
                         body.get("UserName"), body.get("Password"))
    try:
        status, response = device.redfish.post(path, body)
    except TransportError as exc:
        if not isinstance(exc.__cause__, ReadTimeout) or not body.get("Image"):
            raise
        source = urlsplit(body["Image"])
        if source.scheme not in ("smb", "cifs"):
            raise
        port = source.port or 445
        raise TransportError(
            f"Timed out waiting for the BMC to respond to the CIFS mount request. "
            f"Run 'nodevm {device.name} status' to check whether the image mounted before retrying. "
            f"Check whether the BMC can reach the SMB server {source.hostname} on TCP {port}. "
            f"Redfish error: {exc}"
        ) from exc
    if not 200 <= status < 300 or (isinstance(response, dict) and "error" in response):
        raise TransportError("virtual media action {} failed (HTTP {})".format(path, status))
    return status, response


def collect(device, action, options):
    action = (action or "status").strip().lower()
    odm = device.odm
    if action == "diagnose":
        from nodetools_runtime.commands.vm_diagnostics import diagnose
        return diagnose(device, options)
    if action != "status" and not odm.vm_write_supported:
        raise CapUnsupported(
            "virtual media action {!r} has no verified adapter for {}/{}".format(
                action, odm.name, odm.family
            )
        )
    if action in ("mount", "insert"):
        _, image = image_source(options, *odm.vm_protocols)
        if image.scheme == "nfs" and not image.path.lower().endswith(".iso"):
            raise NodetoolsError("mount requires an NFS ISO file URL")
        prepared = odm.vm_prepare(device, options)
        steps = tuple(step for step in odm.vm_mount_steps if step != "enable")
    elif action in ("eject", "umount") and action not in odm.vm_extra_actions:
        steps = (odm.vm_eject_action,)
    elif action == "status" or action in odm.vm_extra_actions:
        steps = (action,)
    else:
        raise CapUnsupported("virtual media action {!r} is unsupported for {}".format(action, odm.name))

    lines = prepared if action in ("mount", "insert") else []
    for step in steps:
        lines.extend(odm.vm(device, step, options))
    return lines


def status_lines(device, parent_paths):
    """Read VirtualMedia slots from manager or system resources that advertise them."""
    media_paths = set()
    lines = []
    empty_collections = {}
    for parent_path in parent_paths:
        parent = common.resource(device, parent_path)
        media = parent.get("VirtualMedia")
        if not isinstance(media, dict) or not media.get("@odata.id"):
            continue
        media_path = media["@odata.id"]
        members = common.resource(device, media_path + "?$expand=.")
        if not isinstance(members.get("Members"), list) or members.get("Members@odata.nextLink"):
            members = common.resource(device, media_path, required=True)
        if (members.get("Members") == [] and not members.get("Members@odata.count")
                and not members.get("Members@odata.nextLink")):
            detail = "VirtualMedia collection is empty"
            summary = getattr(getattr(device, "odm", None), "vm_empty_detail", None)
            if summary:
                detail += summary(parent)
            empty_collections[media_path] = detail
        for member in members.get("Members") or []:
            path = member.get("@odata.id") if isinstance(member, dict) else None
            if not path or path in media_paths:
                continue
            media_paths.add(path)
            data = member if "Inserted" in member else common.resource(device, path, required=True)
            lines.append("{}\tinserted={}\timage={}".format(
                data.get("Id") or path, data.get("Inserted", "unknown"),
                data.get("ImageName") or data.get("Image") or "-",
            ))
    if not lines and not empty_collections:
        raise CapUnsupported("BMC did not return a usable VirtualMedia collection")
    return lines or list(empty_collections.values())


def fresh(device):
    clear = getattr(device.redfish.get, "cache_clear", None)
    if clear:
        clear()


def ready_resource(device, path):
    data = common.resource(device, path, required=True)
    if str(data.get("@odata.id", path)).rstrip("/") != path:
        raise CapUnsupported("Virtual media resource identity mismatch at " + path)
    status = data.get("Status") or {}
    if status.get("State") in ("Disabled", "UnavailableOffline", "Absent"):
        raise CapUnsupported("Virtual media service is unavailable at " + path)
    return data


def ready_slot(device, path):
    data = ready_resource(device, path)
    target = ((data.get("Actions") or {}).get("#VirtualMedia.InsertMedia") or {}).get("target")
    if (not isinstance(data.get("Inserted"), bool)
            or target != path + "/Actions/VirtualMedia.InsertMedia"):
        raise CapUnsupported("BMC did not advertise a usable virtual media slot at " + path)
    return data
