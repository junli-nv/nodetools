"""SYS-822GS-NB3RT HGX B300 model entrypoint."""

from .models import Smc, SmcRedfish


class SmcB300(SmcRedfish):
    """Verified SYS-822GS-NB3RT read layout."""

    inventory_fixed_caps = (*Smc.inventory_fixed_caps, "temp", "inlet", "monitor")
    temp_read_chassis = "1"
    read_system_id = "1"
    read_manager_id = "1"
    read_chassis_id = "1"
    read_firmware_path = "/redfish/v1/UpdateService/FirmwareInventory"
    read_management_fixed = True

    def macs(self, device, action):
        return super().macs(device, action)
