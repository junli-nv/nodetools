"""HPE ProLiant models with independently sampled iLO layouts."""

from nodetools_runtime.oem.fixed_reads import FixedManagementReads
from nodetools_runtime.oem.redfish import ReadOnlyCompute

_THERMAL = "/redfish/v1/Chassis/1/Thermal"


class HpeGeneric(ReadOnlyCompute):
    bmc_user_auto_sol = False


class HpeIlo(FixedManagementReads, ReadOnlyCompute):
    """Shared iLO mechanisms; concrete models declare their own layouts."""

    def __init__(self):
        super().__init__(name="hpe", system_id="1", family="generic")

    def inventory(self, device):
        return self.infrastructure_inventory(device)

    def delete_bmc_user(self, host, name, deadline):
        from nodetools_runtime.oem.vendors.hpe.generic.accounts import delete
        return delete(host, name, deadline)
