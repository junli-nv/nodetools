"""SYS-822GS-NB3RT HGX B300 model entrypoint."""

from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.core.model import generation_for, hardware_identity
from nodetools_runtime.subjects import bios, common

from .models import SmcRedfish, _BIOS_BASE, _BIOS_SD, _SYSTEM


class SmcB300(SmcRedfish):
    """Verified SYS-822GS-NB3RT read layout."""

    inventory_fixed_caps = (*SmcRedfish.inventory_fixed_caps, "temp", "inlet", "monitor")
    temp_read_chassis = "1"
    read_system_id = "1"
    read_manager_id = "1"
    read_chassis_id = "1"
    read_firmware_path = "/redfish/v1/UpdateService/FirmwareInventory"
    read_management_fixed = True

    def bios(self, device, action):
        if action == "base":
            identity = hardware_identity(device)
            if str(identity.get("model") or "").upper() == "SYS-822GS-NB3RT":
                return self._apply_b300_base(device)
        return super().bios(device, action)

    def bios_setup_boot_mode(self, device):
        if generation_for(device) == "b300":
            # SYS-822GS-NB3RT BIOS 2.0 selects the EFI shell for a018.
            # Legacy here only clears the one-time EFI flag (8018).
            return "Legacy"

    def ipmi_boot_mode(self, device):
        if generation_for(device) == "b300":
            return "UEFI"

    def _apply_b300_base(self, device):
        if common.system_path(device, device.vars.get("system_id") or self.bios_system) != _SYSTEM:
            raise CapUnsupported("Supermicro B300 BIOS preset requires Systems/1")
        expected = _BIOS_BASE["Attributes"]
        active = common.resource(device, _SYSTEM + "/Bios", required=True).get("Attributes") or {}
        missing = [key for key in expected if key not in active]
        if missing:
            raise CapUnsupported("BMC did not report active BIOS fields: " + ", ".join(missing))
        pending = common.resource(device, _BIOS_SD, required=True).get("Attributes") or {}
        if all(active[key] == value and pending.get(key, value) == value
               for key, value in expected.items()):
            return [self._label(device, "BIOS base already active: SNC and CPU virtualization disabled.")]
        if any(pending.get(key) != value for key, value in expected.items()):
            bios.stage_flat_base(device, _BIOS_SD, expected)
        return [
            self._label(device, "Pending BIOS: " + ", ".join(
                "{}={}".format(key, value) for key, value in expected.items()
            )),
            self._label(device, "Allow 4 minutes after staging, then power-cycle and verify active BIOS."),
        ]
