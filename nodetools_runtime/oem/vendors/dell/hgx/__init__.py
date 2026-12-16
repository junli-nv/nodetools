"""Dell iDRAC (racadm + OME-PMP telemetry)."""

import re

from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.errors import TransportError
from nodetools_runtime.subjects import common
from nodetools_runtime.subjects import power
from nodetools_runtime.subjects import vm
from nodetools_runtime.oem.base import Oem
from . import diagnostics

_SEL = "/redfish/v1/Managers/iDRAC.Embedded.1/LogServices/Sel"
_SQUEEZE = re.compile(r"\s+")

_SYSTEM = "/redfish/v1/Systems/System.Embedded.1"
_HOST_ID = "System.Embedded.1"


PROFILE = """UncoreFrequencyCompute CpuInterconnectBusLinkPower PowerLimit2
PwrPerfSwitch ProcC1E CustomUncoreFrequencyIO PowerLimit1 MemPatrolScrub
WorkloadConfiguration UncoreFrequencyIO MonitorMwait ProcTurboMode
CustomUncoreFrequencyCompute EnergyPerformanceBias WorkloadProfile ProcPwrPerf
PcieAspmL1 LatencyOptimizedMode SysProfile ProcCStates MemFrequency
EnergyEfficientTurbo MemRefreshRate""".split()
BIOS = _SYSTEM + "/Bios"


class Dell(Oem):
    info_fixed_caps = ("bios", "macs")
    vm_write_supported = True
    diagnostic_read = staticmethod(diagnostics.read)

    name = "dell"
    family = "hgx"
    fan_chassis = ("System.Embedded.1",)
    fan_subsystem_chassis = fan_chassis
    inventory_fixed_caps = ("fan", "psu", "temp")
    psu_read_endpoint = ("System.Embedded.1", "modern")
    temp_read_ipmi = True

    bootorder_system = "System.Embedded.1"
    bootorder_fields = ("Id", "DisplayName")
    bootorder_quoted = False
    bootorder_sep = ","
    bootorder_expand = False

    _LICENSE_TOKENS = (
        "License #",
        "Status",
        "License Description",
        "License Type",
        "Expiration",
    )

    def set_ipmi_lan(self, device, path, current, enabled):
        import time
        if (device.identity.get("manufacturer") != "Dell Inc."
                or device.identity.get("model") != "PowerEdge XE9780"
                or path != "/redfish/v1/Managers/iDRAC.Embedded.1"):
            raise CapUnsupported("IPMI over LAN changes require Dell XE9780 iDRAC")
        uri = path + "/Oem/Dell/DellAttributes/iDRAC.Embedded.1"
        key, limit = "IPMILan.1.Enable", "IPMILan.1.PrivLimit"

        def read():
            return common.resource(device, uri, required=True).get("Attributes") or {}

        before = read().copy()
        if before.get(key) != ("Enabled" if current else "Disabled") or not before.get(limit):
            raise CapUnsupported("inconsistent iDRAC IPMI state or missing privilege limit")
        sol = "IPMISOL.1.Enable"
        targets = {key: "Enabled" if enabled else "Disabled"}
        limits = [limit]
        if enabled:
            if before.get(sol) not in ("Enabled", "Disabled") or not before.get("IPMISOL.1.MinPrivilege"):
                raise CapUnsupported("missing iDRAC SOL state or privilege limit")
            targets[sol] = "Enabled"
            limits.append("IPMISOL.1.MinPrivilege")
        changes = {k: v for k, v in targets.items() if before[k] != v}
        if changes:
            common.require_write_success(uri, device.redfish.patch(uri, {"Attributes": changes}))
            for _ in range(5):
                time.sleep(1)
                after = read()
                if any(after.get(k) != before[k] for k in limits):
                    raise TransportError("IPMI or SOL privilege limit changed or unavailable")
                if all(after.get(k) == v for k, v in targets.items()):
                    break
            else:
                missing = [k for k, v in targets.items() if after.get(k) != v]
                raise TransportError("iDRAC did not confirm " + ", ".join(missing))
        if enabled:
            return "SOL Enabled (updated)" if sol in changes else "SOL Enabled (unchanged)"

    def fan_control(self, device, action):
        if action == "max":
            self._racadm(device, "set", "system.thermalsettings.ThermalProfile", "Maximum Performance")
        elif action == "auto":
            self._racadm(device, "set", "system.thermalsettings.ThermalProfile", "Default Thermal Profile")
        else:
            raise NotImplementedError(action)
        return "ok"

    def power(self, device, action):
        if action == "status":
            path = "/redfish/v1/Systems/" + self.bootorder_system
            state = common.resource(device, path).get("PowerState")
            if state:
                return power.host_status(device.name, state)
        return super().power(device, action)

    def eventlog(self, device, action):
        if action == "clear":
            text = self._clear_one(device, _SEL + "/Actions/LogService.ClearLog")
            return ["{}: {}".format(device.name, text)] if text else []
        lines = []
        for entry in common.entries(device, _SEL + "/Entries", require_members=True):
            row = "{} {} {}".format(
                entry.get("Created") or "NA",
                entry.get("Severity") or "NA",
                entry.get("Message") or "NA",
            )
            ident = entry.get("MessageId") or entry.get("Id")
            lines.append(_SQUEEZE.sub(" ", row).strip() + (f" [SEL {ident}]" if ident else ""))
        return ["{}: {}".format(device.name, line) for line in lines]

    # -- boot-family overrides ------------------------------------------
    def _racadm(self, device, *args):
        from .racadm import Racadm
        racadm = Racadm(
            device.address, device.cred("bmc_username"), device.cred("bmc_password")
        )
        if getattr(getattr(device, "options", None), "debug", False):
            racadm.debug_label = device.name
        return racadm.run(*args)

    def bios_bf3(self, device):
        from .bluefield import configure
        return configure(self, device)

    def bios_bf3_preview(self, device):
        from .bluefield import configure
        return configure(self, device, preview=True)

    def bmc_account(self, device, operation, name=None, value=None):
        from .accounts import account
        return account(self, device, operation, name, value)

    def bluefield_status(self, device):
        return [self._label(device, line) for line in self.diagnostic_read(device, "bf3")]

    def bios(self, device, action):
        if action:
            return self._profile_settings(device)
        if device.vars.get("system_id", _HOST_ID) != _HOST_ID:
            raise CapUnsupported("Dell BIOS requires the host system")
        data = device.redfish.get(BIOS) or {}
        reg = device.redfish.get(BIOS + "/BiosRegistry") or {}
        attrs = data.get("Attributes") if isinstance(data, dict) else None
        entries = reg.get("RegistryEntries") if isinstance(reg, dict) else None
        rows = entries.get("Attributes") if isinstance(entries, dict) else None
        if not isinstance(attrs, dict) or not isinstance(rows, list):
            return self._profile_settings(device)
        groups = {name: {} for name in ("SysProfileSettings", "ProcSettings", "MemSettings", "BootSettings")}
        paths = {f"./{name}Ref": fields for name, fields in groups.items()}
        for row in rows:
            if not isinstance(row, dict):
                return self._profile_settings(device)
            fields = paths.get(row.get("MenuPath"))
            key = row.get("AttributeName")
            if fields is None or row.get("Hidden") is not False or key not in attrs:
                continue
            if key in fields or type(row.get("ReadOnly")) is not bool or attrs[key] is None:
                return self._profile_settings(device)
            if key.startswith("SetBootOrder") and attrs[key] == "":
                continue
            fields[key] = row["ReadOnly"]
        if (data.get("@odata.id") != BIOS or not reg.get("Id")
                or data.get("AttributeRegistry") != reg["Id"]
                or set(groups["SysProfileSettings"]) != set(PROFILE)):
            return self._profile_settings(device)
        lines = []
        for name, fields in groups.items():
            if not fields:
                continue
            lines.append(f"[Key BIOS.Setup.1-1#{name}]")
            for key in PROFILE if name == "SysProfileSettings" else sorted(fields):
                lines.append(("#" if fields[key] else "") + f"{key}={attrs[key]}")
        return [self._label(device, line) for line in lines]

    def macs(self, device, action):
        path = common.system_path(device, device.vars.get("system_id") or _HOST_ID)
        base = path + "/EthernetInterfaces"

        def valid(rows, count):
            return (isinstance(rows, list) and len(rows) == count and count > 0
                    and all(isinstance(r, dict) and r.get("Id") and r.get("UefiDevicePath")
                            and r.get("@odata.id") == base + "/" + r["Id"]
                            and re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}",
                                             r.get("MACAddress") or "")
                            and r["MACAddress"] != "00:00:00:00:00:00"
                            and not int(r["MACAddress"][:2], 16) & 1 for r in rows)
                    and len({r["Id"] for r in rows}) == count
                    and len({r["MACAddress"].lower() for r in rows}) == count)

        data = common.resource(device, base + "?$expand=*($levels=1)")
        rows = data.get("Members")
        if data.get("Members@odata.nextLink") or not valid(rows, data.get("Members@odata.count")):
            listing = common.resource(device, base, required=True)
            if listing.get("Members@odata.nextLink"):
                raise TransportError("incomplete paged EthernetInterfaces")
            ids = common.member_ids(listing)
            if not all(p.startswith(base + "/") and "/" not in p[len(base)+1:] for p in ids):
                raise TransportError("invalid EthernetInterface link")
            rows = [common.resource(device, p, required=True) for p in ids]
            if not valid(rows, listing.get("Members@odata.count")):
                raise TransportError("incomplete or duplicate EthernetInterfaces")
        self._validate_ports(device, path, rows)
        return sorted(self._label(device, "\t".join(r[k] for k in
                      ("Id", "MACAddress", "UefiDevicePath"))) for r in rows)

    def _validate_ports(self, device, path, rows):
        """Models with known physical layouts can check for missing ports."""

    def _profile_settings(self, device):
        out = self._racadm(device, "get", "bios.SysProfileSettings")
        return [
            self._label(device, line) for line in out.splitlines() if line.strip()
        ]

    def netboot(self, device, action):
        lines = []
        for index in range(1, 5):
            endis = self._racadm_field(
                device,
                "BIOS.NetworkSettings.PxeDev{}EnDis".format(index),
                "PxeDev{}EnDis".format(index),
            )
            iface = self._racadm_field(
                device,
                "BIOS.PxeDev{}Settings.PxeDev{}Interface".format(index, index),
                "PxeDev{}Interface".format(index),
            )
            lines.append(self._label(device, "{}\t{}".format(endis, iface)))
        return lines

    def _racadm_field(self, device, key, token):
        out = self._racadm(device, "get", key)
        for line in out.splitlines():
            if token in line:
                return line.replace("\r", "")
        return ""

    # -- virtual media (nodevm.dell / racadm remoteimage) ----------------
    vm_protocols = ("http", "https")
    vm_eject_action = "umount"
    vm_extra_actions = ("enable", "lic")

    def vm_prepare(self, device, options):
        def state():
            text = self._racadm(device, "get", "iDRAC.VirtualMedia.Enable")
            values = re.findall(r"(?im)^\s*Enable\s*=\s*(0|1|enabled|disabled)\s*$", text)
            if len(values) != 1:
                raise CapUnsupported("iDRAC did not report a unique VirtualMedia enable state")
            return values[0].lower() in ("1", "enabled")
        if state():
            return []
        lines = self.vm(device, "enable", options)
        if not state():
            raise TransportError("iDRAC VirtualMedia did not become enabled")
        return lines

    def vm(self, device, action, options=None):
        action = (action or "status").strip().lower() or "status"
        if action == "lic":
            out = self._racadm(device, "license", "view")
            rows = []
            for line in out.splitlines():
                if any(token in line for token in self._LICENSE_TOKENS):
                    rows.append(line.replace("\t", "").replace("\r", ""))
            return self._label_lines(device, rows)
        if action == "enable":
            out = self._racadm(device, "set", "iDRAC.VirtualMedia.Enable", "1")
        elif action in ("mount", "insert"):
            image, _ = vm.image_source(options, "http", "https")
            out = self._racadm(device, "remoteimage", "-c", "-l", image)
        elif action == "umount":
            out = self._racadm(device, "remoteimage", "-d")
        else:
            out = self._racadm(device, "remoteimage", "-s")
        return self._label_lines(
            device, [line for line in out.splitlines() if line.strip()]
        )
