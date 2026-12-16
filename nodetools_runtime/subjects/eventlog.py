"""Event log operations dispatched by device role and OEM."""

from ..errors import CapUnsupported

_READ = ("", "status", "check", "read")


def collect(device, action, options):
    action = (action or "").strip().lower()
    if action in _READ:
        action = "status"
    if device.role == "powershelf" and action == "bmc":
        raise CapUnsupported("pseventlog uses status to read the event log")
    if device.role in ("nvswitch", "powershelf"):
        if action == "hmc":
            raise CapUnsupported("the hmc action is only available for compute trays")
        return device.odm.infrastructure_eventlog(device, action)
    if action not in device.odm.eventlog_actions:
        raise CapUnsupported("event log action unavailable for this OEM: " + action)
    return device.odm.eventlog(device, action)
