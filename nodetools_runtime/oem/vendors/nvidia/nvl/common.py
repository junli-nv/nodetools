"""NVIDIA GB200/GB300 reference tray."""

from nodetools_runtime.subjects import common
from nodetools_runtime.subjects import power
from nodetools_runtime.oem.base import Oem


class NvidiaNvl(Oem):
    name = "gb200"
    family = "nvl"
    fan_profile = "gb200-nvl"
    fan_chassis = ("Chassis_0", "BMC_0")

    def power(self, device, action):
        if action == "status":
            selected = device.vars.get("system_id")
            path = "/redfish/v1/Systems/" + (selected or "System_0")
            state = common.resource(device, path, required=bool(selected)).get("PowerState")
            if state or selected:
                return power.host_status(device.name, state)
        return super().power(device, action)


from nodetools_runtime.oem.compat import preserve_legacy_identity
preserve_legacy_identity(__name__, 'nodetools_runtime.oem.nvl.nvidia', ('NvidiaNvl',), alias=True)
