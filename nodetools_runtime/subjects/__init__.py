"""Info subjects: verbatim ports of the legacy ``node*``/``nvsw*``/``ps*`` scripts.

Each handler takes ``(device, action, options)`` and returns a list of complete
output lines (already prefixed with the node name), so the report layer just
prints them.
"""

from ..errors import CapUnsupported
from . import bios, boot, eventlog, inventory, netboot, power, vm


def bootorder(device, action, options):
    return device.odm.bootorder(device, action)


def macs(device, action, options):
    lines = (device.odm.bmc_macs(device) if action == "bmc"
             else device.odm.macs(device, action))
    if not lines:
        raise CapUnsupported("BMC did not expose " + ("management" if action == "bmc" else "compute tray") + " MAC addresses")
    return lines


HANDLERS = {
    "power": power.collect,
    "eventlog": eventlog.collect,
    "inventory": inventory.collect,
    "boot": boot.collect,
    "bootorder": bootorder,
    "netboot": netboot.collect,
    "macs": macs,
    "bios": bios.collect,
    "vm": vm.collect,
}


def handler_for(name):
    return HANDLERS.get(name)
