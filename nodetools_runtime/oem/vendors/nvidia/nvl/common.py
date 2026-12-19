"""NVIDIA GB200/GB300 reference tray."""

import json
import time

from nodetools_runtime.core.fan_profiles import Profile
from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.oem.base import _body_lines
from nodetools_runtime.subjects import common
from nodetools_runtime.subjects import power
from nodetools_runtime.oem.vendors.ami.media import AmiVirtualMedia
from nodetools_runtime.oem.vendors.nvidia.nvl.tray import GbTray


NVSW_LOG = "/redfish/v1/Systems/System_0/LogServices/EventLog"
PS_LOG = "/redfish/v1/Managers/PMC_0/LogServices/EventLog"

BF3_ATTRIBUTES = {
    "EGM": True,
    "Socket0Pcie0MaxPayloadSize": "Auto",
    "Socket0Pcie6DisableOptionROM": False,
    "Socket1Pcie6DisableOptionROM": False,
    "EnablePcieNicTopology": False,
}


_FAN_PROFILE = Profile(
    name='gb200-nvl', match=(),
    actions={
        'auto': (
            (0x3c, 0x73, 0x00,),
        ),
        'max': (
            (0x3c, 0x73, 0x01,),
            (0x3c, 0x74, 0x64,),
        ),
    },
    ipmi_timeout=8, ipmi_retries=1,
)


class NvidiaNvl(AmiVirtualMedia, GbTray):
    vm_write_supported = True
    name = "gb200"
    family = "nvl"
    fan_profile = "gb200-nvl"

    fan_chassis = ("Chassis_0", "BMC_0")

    legacy_infrastructure = True
    nvswitch_system = "System_0"

    def fan_control_profile(self):
        return _FAN_PROFILE

    def _reset_lines(self, device, base, action):
        _, body = common.post(device, base + "/Actions/ComputerSystem.Reset",
                              {"ResetType": power._RESET[action]})
        text = common.jq_out(body)
        return ["{}: {}".format(device.name, text)] if text else []

    # -- nvswitch power (nvswpower) -------------------------------------
    # Legacy NVIDIA NVSwitch trays use ``Systems/System_0``.
    def nvswitch_power(self, device, action):
        base = "/redfish/v1/Systems/" + self.nvswitch_system
        if action in power._RESET:
            return self._reset_lines(device, base, action)
        data = common.resource(device, base, required=True)
        return ["{}: {}".format(device.name, common.jq(data.get("PowerState")))]

    def powershelf_power(self, device, action):
        base = "/redfish/v1/Systems/" + self.system_id
        if action in power._RESET:
            return self._reset_lines(device, base, action)
        chassis = common.resource(device, "/redfish/v1/Chassis", required=True)
        lines = []
        for oid in common.member_ids(chassis):
            data = device.redfish.get(oid)
            if isinstance(data, dict) and "error" not in data:
                lines.append(
                    "{}: {},{}".format(
                        device.name, data.get("SerialNumber", ""), data.get("PowerState", "")
                    )
                )
        return lines

    def infrastructure_eventlog(self, device, action):
        base = NVSW_LOG if device.role == "nvswitch" else PS_LOG
        if action == "clear":
            status, body = common.post(device, base + "/Actions/LogService.ClearLog", {})
            text = common.body_text(body)
            return ["{}: {}".format(device.name, text)] if text else []
        lines = common.log_lines(device, base + "/Entries", sep=" ")
        return ["{}: {}".format(device.name, line) for line in lines]

    def power(self, device, action):
        if action == "status":
            selected = device.vars.get("system_id")
            path = "/redfish/v1/Systems/" + (selected or "System_0")
            state = common.resource(device, path, required=bool(selected)).get("PowerState")
            if state or selected:
                return power.host_status(device.name, state)
        return super().power(device, action)

    @property
    def netboot_default_system_id(self):
        return self.system_id

    def _reseat(self, device):
        for chassis in ("Chassis_0", "BMC_0"):
            path = "/redfish/v1/Chassis/" + chassis
            data = common.resource(device, path)
            actions = (data.get("Actions") or {}).get("Oem") or {}
            aux = actions.get("#NvidiaChassis.AuxPowerReset") or {}
            target = path + "/Actions/Oem/NvidiaChassis.AuxPowerReset"
            allowed = aux.get("ResetType@Redfish.AllowableValues")
            if aux.get("target") != target or not isinstance(allowed, list) or "AuxPowerCycle" not in allowed:
                continue
            body = common.require_write_success(target, common.post(device, target, {"ResetType": "AuxPowerCycle"}))
            return [self._label(device, line) for line in _body_lines(body, pretty=True)]
        raise CapUnsupported("no advertised NVIDIA AuxPowerCycle action")

    def bios_bf3(self, device):
        path = "/redfish/v1/Systems/{}/Bios/Settings".format(
            self._sys(self.bios_system)
        )
        current = common.resource(device, (path[:-len("/Settings")] if path.endswith("/Settings") else path), required=True)
        attrs = current.get("Attributes")
        if not isinstance(attrs, dict) or not BF3_ATTRIBUTES.keys() <= attrs.keys():
            raise CapUnsupported("NVIDIA BF3 BIOS attributes are unavailable")
        body = common.require_write_success(path, common.patch(device, path, {"Attributes": BF3_ATTRIBUTES}))
        lines = _body_lines(body)
        time.sleep(3)
        data = common.resource(device, path, required=True)
        attrs = data.get("Attributes") or {}
        payload = json.dumps(
            {key: attrs.get(key) for key in BF3_ATTRIBUTES}, indent=2
        )
        lines.extend(payload.splitlines())
        return ["{}:{}".format(device.name, line) for line in lines]
