"""DGXB300 01.01.44 virtual CD service."""
import re
import time
from urllib.parse import urlsplit

from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.subjects import common, vm
from nodetools_runtime.transport.collections import collection_members

MANAGER = "/redfish/v1/Managers/BMC"
MEDIA = MANAGER + "/VirtualMedia"
TOGGLE = MANAGER + "/Actions/Oem/AMIVirtualMedia.EnableRMedia"
DELAY = "Ami.1.0.DelayInActionCompletion"


def _read(device, path):
    row = common.resource(device, path, required=True)
    if row.get("@odata.id", path) != path:
        raise TransportError("Unexpected resource at " + path)
    return row


def _snapshot(device, write=False):
    vm.fresh(device)
    parent = _read(device, MANAGER)
    config = ((parent.get("Oem") or {}).get("Ami") or {}).get("VirtualMedia") or {}
    state = config.get("RMediaStatus")
    if state not in ("Enabled", "Disabled"):
        raise CapUnsupported("Unknown DGX Remote Media state")
    if write:
        system = _read(device, "/redfish/v1/Systems/DGX")
        if (device.vars.get("system_id") not in (None, "DGX")
                or device.vars.get("manager_id") not in (None, "BMC")
                or system.get("Model") != "DGXB300" or system.get("Manufacturer") != "NVIDIA"
                or parent.get("FirmwareVersion") != "01.01.44"):
            raise CapUnsupported("Unverified DGX virtual media target or firmware")
    rows = []
    for ref in collection_members(MEDIA, lambda p: _read(device, p)):
        uri = ref.get("@odata.id", "")
        if not re.fullmatch(MEDIA + r"/CD[0-9]+", uri):
            raise TransportError("Unexpected DGX virtual CD link")
        row = _read(device, uri)
        if (row.get("Id") != uri.split("/")[-1] or row.get("@odata.id") != uri
                or type(row.get("Inserted")) is not bool or "CD" not in row.get("MediaTypes", [])):
            raise TransportError("Invalid virtual CD at " + uri)
        rows.append(row)
    return parent, state, rows


def _empty(row):
    return not row["Inserted"] and not row.get("Image") and not row.get("ImageName")


def _url(row):
    image = row.get("Image") or ""
    if row.get("TransferProtocolType") == "NFS" and image.startswith("//"):
        parsed = urlsplit(image)
        if parsed.netloc.endswith(":0") and not parsed.query and not parsed.fragment:
            return "nfs://" + parsed.netloc[:-2] + parsed.path
    return image


def _lines(state, rows):
    lines = [f"BMC_ID=BMC, RMediaStatus={state}, slots={len(rows)}"]
    for row in rows:
        image = _url(row) or row.get("ImageName") or "-"
        lines.append(f"{row['Id']}\tinserted={row['Inserted']}\timage={image}")
    return lines


def _toggle(device, enable):
    parent, state, rows = _snapshot(device, write=True)
    desired = "Enabled" if enable else "Disabled"
    if not enable and not all(map(_empty, rows)):
        raise CapUnsupported("Eject all media before stopping Remote Media")
    config = ((parent.get("Oem") or {}).get("Ami") or {}).get("VirtualMedia") or {}
    count = config.get("CDInstances")
    if type(count) is not int or count < 1 or len(rows) != (count if state == "Enabled" else 0):
        raise TransportError("Incomplete or transitioning virtual CD collection")
    if state == desired:
        return _lines(state, rows)
    action = parent.get("Actions", {}).get("Oem", {}).get("#AMIVirtualMedia.EnableRMedia", {})
    if action.get("target") != TOGGLE:
        raise CapUnsupported("Missing AMI Remote Media action")
    code, body = device.redfish.post(TOGGLE, {"RMediaState": "Enable" if enable else "Disable"})
    if not 200 <= code < 300:
        raise TransportError(f"Remote Media action failed (HTTP {code})")
    if isinstance(body, dict) and "error" in body:
        error = body["error"] or {}
        info = error.get("@Message.ExtendedInfo") or []
        if (code != 200 or error.get("code") != DELAY or not info
                or not all(m.get("MessageId") == DELAY and m.get("Severity") == "OK" for m in info)):
            raise TransportError("Remote Media action rejected")
    # The BMC advertises a 4-5 second initialization window even if slots appear sooner.
    time.sleep(5)
    for _ in range(10):
        _, state, rows = _snapshot(device)
        if state == desired and len(rows) == (count if enable else 0):
            return _lines(state, rows)
        time.sleep(1)
    raise TransportError("Remote Media transition unconfirmed; check nodevm status")


def _image(options):
    image, url = vm.image_source(options, "nfs")
    if (not url.path.lower().endswith(".iso") or url.query or url.port is not None
            or getattr(options, "vm_user", None) or getattr(options, "vm_password", None)):
        raise CapUnsupported("Use an NFS ISO URL without credentials, port or query")
    return image


def prepare(device, options):
    _image(options)
    _toggle(device, True)
    return []


def run(device, action, options):
    if action == "status":
        _, state, rows = _snapshot(device)
        return _lines(state, rows)
    if action == "stop" and getattr(options, "image", None):
        _image(options)
    if action in ("enable", "stop"):
        return _toggle(device, action == "enable")
    if action not in ("insert", "eject"):
        raise CapUnsupported("Unsupported DGX virtual media action")
    image = _image(options) if action == "insert" or getattr(options, "image", None) else None
    parent, state, rows = _snapshot(device, write=True)
    if action == "eject" and state == "Disabled" and not rows:
        return _lines(state, rows)
    if state != "Enabled" or len(rows) != parent["Oem"]["Ami"]["VirtualMedia"].get("CDInstances"):
        raise TransportError("Remote Media not ready")
    insert = action == "insert"
    if not insert and all(_empty(r) for r in rows):
        return _lines(state, rows)
    matches = [r for r in rows if (_url(r) == image if image else not _empty(r))]
    if insert:
        if matches:
            raise CapUnsupported("Image already present; inspect nodevm status")
        slot = next((r for r in rows if _empty(r)), None)
        if not slot:
            raise CapUnsupported("No empty virtual CD")
    elif len(matches) == 1 and matches[0]["Inserted"]:
        slot = matches[0]
    else:
        raise CapUnsupported("Eject requires exactly one inserted CD matching the URL")
    operation = "InsertMedia" if insert else "EjectMedia"
    uri = slot["@odata.id"]
    target = uri + "/Actions/VirtualMedia." + operation
    action_info = slot.get("Actions", {}).get("#VirtualMedia." + operation, {})
    if action_info.get("target") != target:
        raise CapUnsupported("Missing or mismatched " + operation + " target")
    payload = {}
    if insert:
        path = uri + "/InsertMediaActionInfo"
        if action_info.get("@Redfish.ActionInfo") != path:
            raise CapUnsupported("Missing InsertMedia action metadata")
        params = _read(device, path).get("Parameters", [])
        if not any(p.get("Name") == "TransferProtocolType" and "NFS" in p.get("AllowableValues", []) for p in params):
            raise CapUnsupported("Virtual CD does not advertise NFS")
        payload = {"Image": image, "TransferProtocolType": "NFS", "TransferMethod": "Stream",
                   "WriteProtected": True, "Inserted": True}
    vm.fresh(device)
    current = _read(device, uri)
    if any(current.get(k) != slot.get(k) for k in ("Id", "Inserted", "Image", "ImageName", "Actions")):
        raise TransportError("Virtual CD changed before write")
    code, body = vm.post(device, target, payload)
    task = body.get("@odata.id") if code == 202 and isinstance(body, dict) else None
    if code == 202 and (not isinstance(task, str) or not re.fullmatch(r"/redfish/v1/TaskService/Tasks/[0-9]+", task)):
        raise TransportError("Missing local media task link; check nodevm status")

    if task:
        for _ in range(25):
            time.sleep(1)
            vm.fresh(device)
            progress = _read(device, task)
            phase = progress.get("TaskState")
            if phase in ("Exception", "Killed", "Cancelled", "Interrupted") or progress.get("TaskStatus") == "Critical":
                messages = progress.get("Messages") or []
                reason = messages[0].get("MessageId") if messages else phase
                raise TransportError(f"Virtual media task {task} failed ({reason}); check nodevm status")
            if phase == "Completed":
                break
        else:
            raise TransportError(f"Media task {task} still pending; check nodevm status")
    for _ in range(10):
        time.sleep(1)
        vm.fresh(device)
        row = _read(device, uri)
        mounted = (_url(row) == image and row.get("ConnectedVia") == "URI"
                   and row.get("WriteProtected") is True and row.get("TransferProtocolType") == "NFS")
        if row.get("Inserted") is insert and (mounted if insert else _empty(row)):
            return _lines(state, [row])[1:]
    raise TransportError("Virtual CD change unconfirmed; check nodevm status")
