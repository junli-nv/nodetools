"""NVIDIA GB200/GB300 reference tray."""

import json
import time

from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.oem.base import _body_lines
from nodetools_runtime.subjects import common
from nodetools_runtime.subjects import power
from nodetools_runtime.oem.base import Oem


BF3_ATTRIBUTES = {
    "EGM": True,
    "Socket0Pcie0MaxPayloadSize": "Auto",
    "Socket0Pcie6DisableOptionROM": False,
    "Socket1Pcie6DisableOptionROM": False,
    "EnablePcieNicTopology": False,
}


class NvidiaNvl(Oem):
    vm_write_supported = True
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
            status, body = common.post(device, target, {"ResetType": "AuxPowerCycle"})
            if not 200 <= status < 300 or (isinstance(body, dict) and "error" in body):
                raise TransportError(f"AuxPowerCycle failed (HTTP {status})")
            return [self._label(device, line) for line in _body_lines(body, pretty=True)]
        raise CapUnsupported("no advertised NVIDIA AuxPowerCycle action")

    def bios_bf3(self, device):
        path = "/redfish/v1/Systems/{}/Bios/Settings".format(
            self._sys(self.bios_system)
        )
        current = common.resource(device, path.removesuffix("/Settings"), required=True)
        attrs = current.get("Attributes")
        if not isinstance(attrs, dict) or not BF3_ATTRIBUTES.keys() <= attrs.keys():
            raise CapUnsupported("NVIDIA BF3 BIOS attributes are unavailable")
        status, body = common.patch(device, path, {"Attributes": BF3_ATTRIBUTES})
        if not 200 <= status < 300 or (isinstance(body, dict) and "error" in body):
            raise TransportError(f"BF3 preset failed (HTTP {status})")
        lines = _body_lines(body)
        time.sleep(3)
        data = common.resource(device, path, required=True)
        attrs = data.get("Attributes") or {}
        payload = json.dumps(
            {key: attrs.get(key) for key in BF3_ATTRIBUTES}, indent=2
        )
        lines.extend(payload.splitlines())
        return ["{}:{}".format(device.name, line) for line in lines]
