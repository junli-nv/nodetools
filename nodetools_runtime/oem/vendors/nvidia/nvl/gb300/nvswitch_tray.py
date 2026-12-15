"""NVIDIA N5500_LD, GB300 NVSwitch BMC 88.0002.1962 read layout."""

import re

from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.oem.fixed_reads import FixedManagementReads
from nodetools_runtime.oem.redfish import RedfishDiscovery


NVIDIA_N5500 = {'temp': [{'path': '/redfish/v1/Chassis/MGX_BMC_0/Sensors?$expand=.',
           'kind': 'Members',
           'readings': {'BMC_TEMP': {'unit': 'Cel', 'type': 'Temperature'}}},
          {'path': '/redfish/v1/Chassis/MGX_NVSwitch_0/Sensors?$expand=.',
           'kind': 'Members',
           'readings': {'MGX_NVSwitch_0_TEMP_0': {'unit': 'Cel', 'type': 'Temperature'}}},
          {'path': '/redfish/v1/Chassis/MGX_NVSwitch_1/Sensors?$expand=.',
           'kind': 'Members',
           'readings': {'MGX_NVSwitch_1_TEMP_0': {'unit': 'Cel', 'type': 'Temperature'}}}]}


class NvidiaN5500(FixedManagementReads, RedfishDiscovery):
    name = "nvidia"

    @staticmethod
    def matches_component(product):
        match = re.search(r"(?<![A-Z0-9])N(\d{4})(?!\d)", product)
        if match and match[1] != "5500":
            raise CapUnsupported("conflicting switch model for NVIDIA N5500")
        return bool(match)

    nvos_psu_is_hsc = True
    nvos_fixed_caps = ("psu",)
    inventory_fixed_caps = ("temp",)
    direct_read_sets = NVIDIA_N5500
    bmc_psu_collection = "/redfish/v1/Chassis/{}/PowerSubsystem/PowerSupplies"
    family = "nvl"
    read_system_id = "System_0"
    read_manager_id = "BMC_0"
    read_chassis_id = "System_0"
    read_log_paths = {
        "status": (("Systems", "system_id", "System_0"), "/LogServices/EventLog/Entries"),
        "bmc": (("Managers", "manager_id", "BMC_0"), "/LogServices/EventLog/Entries"),
    }



ADAPTER_CLASS = NvidiaN5500
REGISTRATION_SCOPE = 'model-registration'
