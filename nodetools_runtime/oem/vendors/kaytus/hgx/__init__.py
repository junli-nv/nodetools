"""KAYTUS KR9288-X3-A0-F0-01 with the Aivres-compatible Redfish layout."""

from . import monitor
from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.subjects import common
from nodetools_runtime.subjects import power
from nodetools_runtime.oem.vendors.aivres.hgx.models import AivresRedfish


class KaytusKr9288(AivresRedfish):
    monitor_plan = staticmethod(monitor.layout)

    @staticmethod
    def fallback(identity, capability):
        if capability == "fan" and str(identity.get("model") or "").upper().startswith("KR9288-X3-"):
            return "aivres"

    network_bbs_write = True
    inventory_fixed_caps = (*AivresRedfish.inventory_fixed_caps, "temp", "inlet", "monitor")
    temp_read_chassis = "1"
    read_system_id = "1"
    read_manager_id = "1"
    read_chassis_id = "1"
    read_firmware_path = "/redfish/v1/UpdateService/FirmwareInventory"
    read_management_fixed = True

    system_id = "1"
    bmc_id = "1"
    psu_read_chassis = ("1",)

    def bios(self, device, action):
        if action != "pending":
            return super().bios(device, action)
        path = self.system_path + "/Bios/Settings"
        data = common.resource(device, path, required=True)
        if not isinstance(data.get("Attributes"), dict):
            raise CapUnsupported("pending BIOS response has no Attributes object")
        if not data["Attributes"]:
            return [self._label(device, "No pending BIOS settings")]
        return super().bios(device, action)

    def macs(self, device, action):
        return [self._label(device, line) for line in self._compute_mac_rows(device, validated=True)]

    def power(self, device, action):
        resets = {
            "on": ("On",), "off": ("ForceOff",), "reset": ("ForceRestart",),
            "cycle": ("PowerCycle",),
        }
        if action not in ("status", *resets):
            raise CapUnsupported("no verified KR9288 power action {!r}".format(action))
        data = common.resource(device, self.system_path, required=True)
        if action == "status":
            return power.host_status(device.name, data.get("PowerState"))
        chosen = common.reset_system(device, self.system_path, data, resets[action])
        return [self._label(device, "Accepted " + chosen)]

    def eventlog(self, device, action):
        if action != "clear":
            return super().eventlog(device, action)
        targets = [
            common.action_target(common.resource(device, log, required=True), "LogService.ClearLog", log)[0]
            for log in self.event_logs
        ]
        for target in targets:
            common.require_write_success(target, common.post(device, target))
        return [self._label(device, "Accepted clear SEL and IDL")]

    def boot(self, device, action):
        boot_target = {"pxe": "Pxe", "disk": "Hdd", "bios": "BiosSetup", "cdrom": "Cd"}
        target = boot_target.get(action or "pxe")
        if not target:
            raise CapUnsupported("no verified KR9288 boot target {!r}".format(action))
        boot = common.resource(device, self.system_path, required=True).get("Boot") or {}
        if target not in (boot.get("BootSourceOverrideTarget@Redfish.AllowableValues") or ()):
            raise CapUnsupported("BMC does not advertise boot target " + target)
        common.require_write_success(self.system_path, common.patch(device, self.system_path, {
            "Boot": {"BootSourceOverrideEnabled": "Once", "BootSourceOverrideTarget": target},
        }))
        return [self._label(device, "One-time boot target staged: " + target)]

    def netboot(self, device, action):
        if action == "pxe":
            return self.boot(device, "pxe")
        if action == "mac":
            return self.macs(device, action)
        if action == "net":
            return self.bootorder(device, action)
        if action not in (None, "", "status"):
            raise CapUnsupported("no verified KR9288 netboot action {!r}".format(action))
        boot = common.resource(device, self.system_path, required=True).get("Boot") or {}
        state = ", ".join("{}={}".format(key, boot.get(key, "-")) for key in (
            "BootSourceOverrideEnabled", "BootSourceOverrideMode", "BootSourceOverrideTarget",
        ))
        return [self._label(device, state)]
