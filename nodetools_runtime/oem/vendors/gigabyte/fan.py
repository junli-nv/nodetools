"""Gigabyte fan reads: host Manager ID selects the fan-bearing chassis."""
from nodetools_runtime.caps import common, fan


def read(device):
    selected = device.vars.get("chassis_id") or device.vars.get("manager_id")
    if selected:
        return fan._from_known_subsystem(device, (selected,))
    managers = [ident for ident in common.discover_ids(device.redfish, "/redfish/v1/Managers")
                if "hgx" not in ident.lower()]
    if len(managers) == 1:
        return fan._from_known_subsystem(device, managers)
    return []
