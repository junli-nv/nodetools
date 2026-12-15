"""GB compute-tray log layout and legacy display formats."""

import re

from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.oem.base import Oem
from nodetools_runtime.subjects import common


def _format_mac(mac_a):
    """``query_gb200_macs`` MAC rendering: chars 4..16 colon-separated, cut to 17."""
    body = mac_a[4:16]
    return ":".join(body[i : i + 2] for i in range(0, len(body), 2))[:17]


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
        for row in self._boot_option_rows(device):
            if "PXEv4" not in row and not re.search("PXE.*IPv4", row):
                continue
            sed = row.replace("/MAC", '"MAC').replace("/IPv4", '"IPv4')
            parts = sed.split('"')
            boot = parts[1] if len(parts) > 1 else ""
            bus_b = parts[5] if len(parts) > 5 else ""
            mac_a = parts[6] if len(parts) > 6 else ""
            lines.append("OS {} {} {}".format(boot, _format_mac(mac_a), bus_b))
        return ["{}:{}".format(device.name, line) for line in lines]

    # -- BIOS settings (nodebios) ---------------------------------------
    def bios(self, device, action):
        if action == "bf3":
            raise CapUnsupported(f"BF3 settings are unsupported for {self.name}")
        rows = self._bios_rows(device, ("MAPIDS", "SETUP006"))
        return ["{}:{}".format(device.name, row) for row in rows]
