"""GB compute-tray log layout and legacy display formats."""

import re

from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.oem.base import Oem
from nodetools_runtime.subjects import boot_nics, common, firmware


class GbTray(Oem):
    family = "nvl"
    bmc_id = "BMC_0"
    hgx_baseboard_id = "HGX_Baseboard_0"

    # -- event log (nodeeventlog) ---------------------------------------
    def eventlog(self, device, action):
        if action == "clear":
            return self._clear_eventlog(device)
        if action == "bmc":
            return self._sel_lines(device)
        return self._hgx_log_lines(device)

    def _clear_eventlog(self, device):
        lines = []
        sys_log = "/redfish/v1/Systems/{}/LogServices/EventLog".format(self.system_id)
        bmc = "/redfish/v1/Managers/{}".format(self.bmc_id)
        for path in (
            sys_log + "/Actions/LogService.ClearLog",
            bmc + "/LogServices/SEL/Actions/LogService.ClearLog",
            bmc + "/LogServices/EventLog/Actions/LogService.ClearLog",
        ):
            text = self._clear_one(device, path)
            if text:
                lines.append("{}[BMC]: {}".format(device.name, text))
        text = self._sel_clear(device)
        if text:
            lines.append("{}[BMC]: {}".format(device.name, text))
        hgx = "/redfish/v1/Systems/{}/LogServices/EventLog/Actions/LogService.ClearLog".format(
            self.hgx_baseboard_id
        )
        text = self._clear_one(device, hgx)
        if text:
            lines.append("{}[HMC]: {}".format(device.name, text))
        return lines

    def _hgx_log_lines(self, device):
        path = "/redfish/v1/Systems/{}/LogServices/EventLog/Entries".format(
            self.hgx_baseboard_id
        )
        rows = []
        for entry in common.entries(device, path):
            rows.append(
                "\t".join(
                    str(entry.get(key, ""))
                    for key in ("Created", "Severity", "Message")
                )
            )
        rows.sort()
        return ["{}[HMC]: {}".format(device.name, row) for row in rows]

    # -- MAC addresses (nodemacs) ---------------------------------------
    def macs(self, device, action):
        lines = []
        system = common.system_path(device, device.vars.get("system_id") or self.system_id)
        for _, item in boot_nics.members(device, system + "/BootOptions", required=True):
            name = str(item.get("DisplayName") or "")
            path = str(item.get("UefiDevicePath") or "")
            if not re.search(r"PXEv4|PXE.*IPv4", name + " " + path, re.I):
                continue
            match = re.search(r"MAC\(([0-9a-f]{12})(?:,|\))", path, re.I)
            if match:
                raw = match.group(1)
                mac = ":".join(raw[i:i+2] for i in range(0, 12, 2))
                location = path[:match.start()].rstrip("/")
            else:
                match = re.search(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", name + " " + path, re.I)
                mac = match.group() if match else "NA"
                location = path
            boot = item.get("BootOptionReference") or item.get("Id") or "NA"
            lines.append(f"OS {boot} {mac} {location or name or 'NA'}")
        manager = device.vars.get("manager_id") or self.bmc_id
        if "/" in manager:
            raise CapUnsupported("invalid manager_id")
        base = firmware.link("/redfish/v1/Managers/" + manager) + "/EthernetInterfaces"
        for uri, item in boot_nics.members(device, base):
            ident = item.get("Id") or uri.rsplit("/", 1)[-1]
            mac = item.get("MACAddress") or item.get("PermanentMACAddress") or "NA"
            lines.append(f"BMC {ident} {mac}")
        return ["{}:{}".format(device.name, line) for line in lines]

    # -- BIOS settings (nodebios) ---------------------------------------
    def bios(self, device, action):
        if action == "bf3":
            raise CapUnsupported(f"BF3 settings are unsupported for {self.name}")
        rows = self._bios_rows(device, ("MAPIDS", "SETUP006"))
        return ["{}:{}".format(device.name, row) for row in rows]
