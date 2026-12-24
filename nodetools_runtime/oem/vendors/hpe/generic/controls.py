"""Validated resources and controls for the sampled HPE DL380 Gen11."""
import re
import math
import time

from requests.exceptions import ReadTimeout, ConnectionError

from nodetools_runtime.errors import AuthError
from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.errors import TransportError
from nodetools_runtime.subjects import common
from nodetools_runtime.subjects import vm


def path(device, collection, key, suffix=""):
    ident = device.vars.get(key) or "1"
    if not re.fullmatch(r"[A-Za-z0-9_-]+", ident):
        raise CapUnsupported("invalid HPE resource selection")
    return "/redfish/v1/" + collection + "/" + ident + suffix


def resource(device, uri):
    data = common.resource(device, uri, required=True)
    if str(data.get("@odata.id", uri)).rstrip("/") != uri:
        raise CapUnsupported("HPE resource identity mismatch at " + uri)
    return data


def slots(device):
    base = path(device, "Managers", "manager_id", "/VirtualMedia")
    out = []
    for ident, expected in (("1", {"Floppy", "USBStick"}), ("2", {"CD", "DVD"})):
        uri = base + "/" + ident
        data = resource(device, uri)
        if (data.get("Id") != ident or set(data.get("MediaTypes") or []) != expected
                or not isinstance(data.get("Inserted"), bool)):
            raise CapUnsupported("unverified HPE virtual media layout at " + uri)
        out.append((uri, data))
    return out


def status(device):
    return [str(data["Id"]) + "\tinserted=" + str(data["Inserted"])
            + "\timage=" + str(data.get("ImageName") or data.get("Image") or "-")
            for _, data in slots(device)]


def identity(device):
    data = resource(device, path(device, "Systems", "system_id"))
    if (data.get("Manufacturer") != "HPE"
            or data.get("Model") != "ProLiant DL380 Gen11"):
        raise CapUnsupported("control requires an identified HPE ProLiant DL380 Gen11")


def prepare_media(device, options):
    identity(device)
    requested, _ = vm.image_source(options, "http", "https")
    if getattr(options, "vm_user", None) or getattr(options, "vm_password", None):
        raise CapUnsupported("HPE HTTP(S) media does not accept separate share credentials")
    uri, current = slots(device)[1]
    if current["Inserted"] and current.get("Image") != requested:
        raise CapUnsupported("HPE optical slot is occupied; eject the existing image explicitly")
    target = ((current.get("Actions") or {}).get("#VirtualMedia.InsertMedia") or {}).get("target")
    if target != uri + "/Actions/VirtualMedia.InsertMedia":
        raise CapUnsupported("HPE virtual media action target mismatch")
    service = path(device, "Managers", "manager_id", "/NetworkProtocol")
    def enabled():
        data = resource(device, service)
        value = (data.get("VirtualMedia") or {}).get("ProtocolEnabled")
        if not isinstance(value, bool):
            raise CapUnsupported("HPE did not report VirtualMedia.ProtocolEnabled as boolean")
        configuration = ((data.get("Oem") or {}).get("Hpe") or {}).get("ConfigurationSettings")
        if configuration not in ("Current", "SomePendingReset"):
            raise CapUnsupported("HPE did not confirm whether network settings are active")
        if value and configuration == "SomePendingReset":
            raise TransportError("HPE VirtualMedia requires an iLO reset because network settings are pending; "
                                 "mount was not attempted. Reset iLO separately, then retry mount.")
        return value
    if enabled():
        return
    device.redfish.close()
    try:
        result = device.redfish.patch(service, {"VirtualMedia": {"ProtocolEnabled": True}})
    except AuthError:
        raise
    except TransportError as exc:
        if not isinstance(exc.__cause__, (ReadTimeout, ConnectionError)):
            raise
        # A lost response is uncertain, not permission to repeat the PATCH.
        device.redfish.close()
        vm.fresh(device)
        if enabled():
            return
        raise TransportError("HPE VirtualMedia enable outcome was not confirmed; mount was not attempted") from exc
    code, body = result
    info = (body.get("error") or {}).get("@Message.ExtendedInfo", []) if isinstance(body, dict) else []
    reset = any(isinstance(item, dict) and str(item.get("MessageId", "")).split(".")[-1]
                in ("ResetRequired", "InterfaceDisabledResetRequired") for item in info)
    if isinstance(code, int) and 200 <= code < 300 and reset:
        vm.fresh(device)
        resource(device, service)  # Read staged state without treating it as activation.
        raise TransportError("HPE VirtualMedia enable requires an iLO reset; mount was not attempted. "
                             "Reset iLO separately during an approved window, then retry mount.")
    require_write(result)
    vm.fresh(device)
    if not enabled():
        raise TransportError("HPE VirtualMedia service did not become enabled; mount was not attempted")


def media(device, action, options):
    if action == "status":
        return status(device)
    identity(device)
    if action not in ("insert", "eject"):
        raise CapUnsupported("HPE virtual media supports status/mount/eject")
    requested = getattr(options, "image", None)
    if getattr(options, "vm_user", None) or getattr(options, "vm_password", None):
        raise CapUnsupported("HPE HTTP(S) media does not accept separate share credentials")
    if requested or action == "insert":
        requested, _ = vm.image_source(options, "http", "https")
    media_slots = slots(device)
    uri, current = media_slots[1]
    mounted = current.get("Image")
    if action == "insert":
        if current["Inserted"]:
            if mounted == requested:
                return status(device)
            raise CapUnsupported("HPE optical slot is occupied; eject the existing image explicitly")
        body = {"Image": requested, "Inserted": True, "WriteProtected": True}
        verb = "InsertMedia"
    else:
        if not current["Inserted"]:
            return status(device)
        if not requested and media_slots[0][1]["Inserted"]:
            raise CapUnsupported("Multiple media inserted. Specify the optical image URL")
        if requested and mounted != requested:
            raise CapUnsupported("HPE eject requires the exact currently mounted image URL")
        body, verb = {}, "EjectMedia"
    expected = uri + "/Actions/VirtualMedia." + verb
    target = ((current.get("Actions") or {}).get("#VirtualMedia." + verb) or {}).get("target")
    if target != expected:
        raise CapUnsupported("HPE virtual media action target mismatch")
    device.redfish.close()  # Obtain a fresh connection before the non-retried POST.
    require_write(device.redfish.post(target, body))
    actual = resource(device, uri)
    inserted = action == "insert"
    if (actual.get("Inserted") is not inserted
            or (inserted and actual.get("Image") != requested)):
        raise TransportError("HPE virtual media readback mismatch; check status before retrying")
    return status(device)

def require_write(result):
    """iLO can wrap success messages in an error-shaped HTTP 200 body."""
    code, body = result
    if not isinstance(code, int) or not 200 <= code < 300:
        raise TransportError("HPE write rejected (HTTP {})".format(code))
    if isinstance(body, dict) and "error" in body:
        error = body["error"]
        entries = error.get("@Message.ExtendedInfo") if isinstance(error, dict) else None
        messages = [entry.get("MessageId") for entry in entries
                    if isinstance(entry, dict)] if isinstance(entries, list) else []
        if (not messages or len(messages) != len(entries)
                or any(not isinstance(mid, str) or not mid.startswith("Base.")
                       or not mid.endswith(".Success") for mid in messages)):
            raise TransportError("HPE write is not confirmed: " + str(messages))
    return body

def fan_control(device, action):
    identity(device)
    target = {"max": "MaximumCooling", "auto": "OptimalCooling"}.get(action)
    if target is None:
        raise CapUnsupported("HPE supports fan auto/max, not fixed PWM")
    uri = path(device, "Chassis", "chassis_id", "/ThermalSubsystem")
    data = resource(device, uri)
    settings = (data.get("Oem") or {}).get("Hpe") or {}
    if not all(k in settings for k in ("ThermalConfiguration", "FanPercentMinimum")):
        raise CapUnsupported("HPE thermal configuration is unavailable")
    desired = {"ThermalConfiguration": target}
    if action == "auto":
        desired["FanPercentMinimum"] = 0
    restart_expected = False
    if not all(settings.get(k) == v for k, v in desired.items()):
        deadline = getattr(device.redfish, "_deadline", None)
        remaining = (deadline - time.monotonic()) if deadline is not None else 0
        if remaining < 180:
            raise CapUnsupported("HPE cooling changes can reset iLO; use "
                                 "--node-timeout 210 before issuing a change")
        device.redfish.close()
        try:
            result = common.patch(device, uri, {"Oem": {"Hpe": desired}})
        except TransportError as exc:
            if not isinstance(exc.__cause__, (ReadTimeout, ConnectionError)):
                raise
            # The request may have applied before its response was lost.
            # Do not repeat it. Confirm the intended physical state below.
            restart_expected = True
        else:
            try:
                require_write(result)
            except TransportError:
                code, body = result
                error = body.get("error") if isinstance(body, dict) else None
                entries = error.get("@Message.ExtendedInfo") if isinstance(error, dict) else None
                if not (code == 200 and isinstance(entries, list) and entries
                        and all(isinstance(e, dict)
                                and re.fullmatch(r"iLO\.\d+\.\d+\.ResetInProgress",
                                                 str(e.get("MessageId"))) for e in entries)):
                    raise
                restart_expected = True
    _fan_readback(device, uri, desired, action, restart_expected=restart_expected)


def _fan_readback(device, uri, desired, action, *, restart_expected=False):
    rf = device.redfish
    deadline = getattr(rf, "_deadline", None) or (time.monotonic() + 30)
    thermal_uri = path(device, "Chassis", "chassis_id", "/Thermal")
    if restart_expected:
        # Avoid accepting the brief pre-reset window as completed recovery.
        time.sleep(min(30, max(0, deadline - time.monotonic())))
    for attempt in range(64):
        if time.monotonic() >= deadline:
            break
        if attempt:
            time.sleep(min(5, max(0, deadline - time.monotonic())))
        probe = rf.fork()
        try:
            code, config = probe.get_raw(uri)
            if code in (401, 403):
                raise AuthError("HPE fan readback authorization rejected")
            if code != 200 or not isinstance(config, dict):
                continue
            if str(config.get("@odata.id", uri)).rstrip("/") != uri:
                raise CapUnsupported("HPE thermal configuration identity mismatch")
            actual = (config.get("Oem") or {}).get("Hpe") or {}
            if not all(actual.get(k) == v for k, v in desired.items()):
                continue
            code, data = probe.get_raw(thermal_uri)
            if code in (401, 403):
                raise AuthError("HPE fan readback authorization rejected")
            if code != 200 or not isinstance(data, dict):
                continue
            if str(data.get("@odata.id", thermal_uri)).rstrip("/") != thermal_uri:
                raise CapUnsupported("HPE fan readback identity mismatch")
            fans = data.get("Fans")
            if not isinstance(fans, list) or len(fans) != 6:
                continue
            if {f.get("MemberId") for f in fans if isinstance(f, dict)} != {str(i) for i in range(6)}:
                continue
            if any(not isinstance(f.get("Reading"), (int,float))
                   or isinstance(f.get("Reading"), bool)
                   or not math.isfinite(f["Reading"]) or not 0 <= f["Reading"] <= 100
                   or f.get("ReadingUnits") != "Percent"
                   or (f.get("Status") or {}).get("Health") != "OK" for f in fans):
                continue
            if action == "max" and not all(f["Reading"] == 100 for f in fans):
                continue
            return
        finally:
            if probe is not rf:
                rf.transport_errors += getattr(probe, "transport_errors", 0)
            probe.close()
    raise TransportError("HPE fan change is not confirmed within the node budget; "
                         "read fan status before retrying any write")
