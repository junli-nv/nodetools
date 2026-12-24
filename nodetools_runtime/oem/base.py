"""Shared protocol helpers and adapter defaults."""

import json
import re

from nodetools_runtime.core import fan_profiles
from ..errors import CapUnsupported, NodetoolsError, TransportError
from ..subjects import boot, common, firmware, inventory, power

FIRMWARE = "/redfish/v1/UpdateService/FirmwareInventory"


def _parse_sel(text):
    """Reproduce ``func.sh``'s ``sel list | awk`` transform."""
    out = []
    for line in text.splitlines():
        parts = line.split("|")
        if len(parts) < 3:
            continue
        date = parts[1].replace(" ", "")
        time = parts[2].replace(" ", "")
        seg = date.split("/")
        if len(seg) == 3:
            date = "{}-{}-{}".format(seg[2], seg[0], seg[1])
        tail = " ".join(part.strip() for part in parts[3:6]).strip()
        out.append("{}T{} {}".format(date, time, tail).strip())
    out.sort()
    return out


def _jq_r(value):
    """Render a JSON value the way ``jq -r`` prints a scalar."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    return str(value)


def _grep_word(rows, token):
    """Reproduce ``grep -w <token>`` over a list of lines."""
    if token == "":
        return list(rows)
    pattern = re.compile(
        r"(?<![A-Za-z0-9_]){}(?![A-Za-z0-9_])".format(re.escape(token))
    )
    return [row for row in rows if pattern.search(row)]


def _body_lines(body, pretty=False):
    """Split a Redfish response body into display lines."""
    if isinstance(body, (dict, list)):
        text = json.dumps(body, indent=2) if pretty else json.dumps(body)
    elif isinstance(body, str):
        text = body.strip()
    else:
        text = ""
    return text.splitlines() if text else []


class Oem:
    name = "generic"
    family = "generic"
    fan_chassis = ("Chassis_0", "1", "System.Embedded.1", "DGX")

    system_id = "system"

    # -- boot-family hooks (overridden per ODM) -------------------------
    # ``None`` means "use system_id".
    bootorder_system = None
    bios_system = None
    bootorder_fields = ("Id", "DisplayName", "UefiDevicePath")
    bootorder_quoted = True
    bootorder_sep = "\t"
    bootorder_expand = True

    # -- controls --------------------------------------------------------
    fan_actions = ("auto", "max")
    fan_profile = None

    vm_write_supported = False
    vm_extra_actions = ()
    vm_eject_action = "eject"
    vm_mount_steps = ("insert",)

    def vm(self, device, action, options=None):
        raise CapUnsupported("virtual media unavailable for " + self.name)

    def bmc_macs(self, device):
        raise CapUnsupported("BMC MAC query unavailable for " + self.name)

    def sensor_report(self, device):
        raise CapUnsupported("full telemetry unavailable for " + self.name)

    def clear_task_queue(self, device, dry_run):
        raise CapUnsupported("queue clearing unavailable for " + self.name)

    def cancel_task(self, device, task_id, dry_run):
        raise CapUnsupported("task cancellation unavailable for " + self.name)

    def bmc_account(self, device, operation, name=None, value=None):
        raise CapUnsupported("BMC account operations unavailable for " + self.name)

    def set_ipmi_lan(self, device, path, current, enabled):
        raise CapUnsupported("IPMI over LAN changes unsupported for " + self.name)

    def fan_control_profile(self):
        return None

    def fan_control(self, device, action):
        profile = self.fan_control_profile()
        if profile is not None:
            return fan_profiles.execute(device, profile, action)
        raise CapUnsupported(
            "fan action {!r} not supported for ODM {!r}".format(action, self.name)
        )

    # -- power (nodepower) ----------------------------------------------
    def power(self, device, action):
        if action == "reseat":
            return self._reseat(device)
        if not device.ipmi:
            raise CapUnsupported("ipmitool unavailable for {}".format(device.name))
        try:
            out = device.ipmi.power(action).strip()
        except NodetoolsError:
            raise
        except Exception as exc:
            raise TransportError("IPMI power {} failed ({})".format(
                action, type(exc).__name__
            )) from exc
        if action == "status":
            return power.host_status(device.name, out)
        return ["{}: {}".format(device.name, out or "N/A")]

    def nvswitch_power(self, device, action):
        raise CapUnsupported("NVSwitch power unavailable for " + self.name)

    def powershelf_power(self, device, action):
        raise CapUnsupported("PowerShelf power unavailable for " + self.name)

    def infrastructure_eventlog(self, device, action):
        raise CapUnsupported("infrastructure logs unavailable for " + self.name)

    def infrastructure_inventory(self, device):
        return inventory._firmware(device)

    def _reseat(self, device):
        raise CapUnsupported(f"AUX power cycle is unsupported for {self.name}")

    eventlog_actions = ("status", "bmc", "hmc", "clear")

    def eventlog(self, device, action):
        raise CapUnsupported("event log unavailable for " + self.name)

    def _clear_one(self, device, path):
        body = common.require_write_success(path, common.post(device, path, {}))
        return common.jq_out(body)

    def _sel_clear(self, device):
        if not device.ipmi:
            return ""
        try:
            return device.ipmi.run("sel", "clear").strip()
        except Exception:  # noqa: BLE001
            return ""

    def _sel_lines(self, device):
        if not device.ipmi:
            raise CapUnsupported("ipmitool unavailable for {}".format(device.name))
        try:
            raw = device.ipmi.run("sel", "list")
        except Exception:  # noqa: BLE001
            raw = ""
        return [
            "{}[BMC]: {}".format(device.name, line) for line in _parse_sel(raw)
        ]

    # -- firmware inventory (nodeinventory) -----------------------------
    def firmware_inventory(self, device):
        rows = _firmware_id_version(device, FIRMWARE)
        # query_firmware prints ``${node}:${line}`` with no space after the colon.
        return ["{}:{}".format(device.name, row) for row in common.column_t(rows)]

    # -- boot device (nodeboot) -----------------------------------------
    def boot(self, device, action):
        action = (action or "").strip().lower()
        if action not in boot.TARGETS:
            raise CapUnsupported("unsupported boot device {!r}".format(action))

        explicit_system = device.vars.get("system_id")
        if explicit_system:
            target = boot.redfish_once(device, action, explicit_system)
            return [self._label(device, "One-time boot target accepted via Redfish: " + target)]

        if device.ipmi:
            try:
                out = boot.ipmi_once(device, device.ipmi, action)
            except boot.BootUnconfirmed:
                raise
            except TransportError as exc:
                ipmi_error = str(exc)
            else:
                lines = [self._label(device, line.rstrip("\r")) for line in out.splitlines() if line.strip()]
                return lines or [self._label(device, "One-time boot target accepted via IPMI: " + action)]
        else:
            ipmi_error = "ipmitool unavailable"

        try:
            target = boot.redfish_once(device, action, self.bootorder_system)
        except NodetoolsError as exc:
            raise TransportError("IPMI bootdev failed ({}); Redfish fallback failed ({})".format(
                ipmi_error, exc
            )) from exc
        return [self._label(device, "One-time boot target accepted via Redfish fallback: " + target)]

    # -- boot order (nodebootorder) -------------------------------------
    def bootorder(self, device, action):
        rows = self._boot_option_rows(device)
        lines = []
        for item in self._boot_order(device):
            token = item[4:] if item.startswith("Boot") else item
            matches = _grep_word(rows, token) or _grep_word(rows, item)
            lines.extend(matches)
        return [self._label(device, line, spaced=True) for line in lines]

    def macs(self, device, action):
        raise CapUnsupported("MAC addresses unavailable for " + self.name)

    def bios(self, device, action):
        raise CapUnsupported("BIOS unavailable for " + self.name)

    # -- network boot override (nodenetboot) ----------------------------
    def netboot(self, device, action):
        if action != "pxe":
            raise CapUnsupported("unsupported legacy network boot action")
        return self.boot(device, "pxe")

    # -- boot-family helpers --------------------------------------------
    def _sys(self, override):
        return override or self.system_id

    def _label(self, device, line, spaced=True):
        if spaced:
            return "{}: {}".format(device.name, line)
        return "{}:{}".format(device.name, line)

    def _label_lines(self, device, lines, spaced=True):
        return [self._label(device, line, spaced) for line in lines]

    def _boot_option_rows(self, device):
        rows = []
        for member in self._boot_members(device, self.bootorder_expand):
            cells = []
            for field in self.bootorder_fields:
                value = member.get(field, "")
                cells.append(json.dumps(value) if self.bootorder_quoted else _jq_r(value))
            rows.append(self.bootorder_sep.join(cells))
        return rows

    def _boot_system_path(self, device):
        return "/redfish/v1/Systems/" + self._sys(self.bootorder_system)

    def _boot_members(self, device, expand=True):
        suffix = "/BootOptions?$expand=." if expand else "/BootOptions"
        path = self._boot_system_path(device) + suffix
        coll = common.resource(device, path, required=True)
        out = []
        for member in coll.get("Members") or []:
            if not isinstance(member, dict):
                continue
            if len(member) > 1:
                out.append(member)
                continue
            oid = member.get("@odata.id")
            if not oid:
                continue
            data = device.redfish.get(oid)
            if isinstance(data, dict) and "error" not in data:
                out.append(data)
        return out

    def _boot_order(self, device, quoted=False):
        path = self._boot_system_path(device) + "?$select=Boot/BootOrder"
        data = common.resource(device, path, required=True)
        order = (data.get("Boot") or {}).get("BootOrder") or []
        return [json.dumps(item) if quoted else _jq_r(item) for item in order]

    def _iface_members(self, device, path):
        coll = common.resource(device, path)
        out = []
        for oid in common.member_ids(coll):
            data = device.redfish.get(oid)
            if isinstance(data, dict) and "error" not in data:
                out.append(data)
        return out

    def _iface_rows(self, device, path, fields, sep="\t"):
        rows = []
        for data in self._iface_members(device, path):
            rows.append(sep.join(_jq_r(data.get(field, "")) for field in fields))
        return rows

    def _system_macs(self, device, system):
        lines = self._iface_rows(
            device,
            "/redfish/v1/Systems/{}/EthernetInterfaces".format(system),
            ("Id", "MACAddress", "UefiDevicePath"),
        )
        return [self._label(device, line) for line in lines]

    def bios_path(self, device):
        return "/redfish/v1/Systems/{}/Bios".format(self._sys(self.bios_system))

    def _bios_rows(self, device, excludes=(), sort=False):
        return self._bios_rows_at(device, self.bios_path(device), excludes=excludes, sort=sort)

    def _bios_rows_at(self, device, path, excludes=(), sort=False):
        data = common.resource(device, path, required=True)
        rows = [
            "{}={}".format(key, _jq_r(value))
            for key, value in (data.get("Attributes") or {}).items()
        ]
        if excludes:
            rows = [row for row in rows if not any(x in row for x in excludes)]
        if sort:
            rows = sorted(set(rows))
        return rows

    # -- helpers ---------------------------------------------------------
    def _ipmi_raw(self, device, *payload):
        if not device.ipmi:
            raise CapUnsupported("ipmitool unavailable for {}".format(device.name))
        return device.ipmi.raw(*payload)

    def _members(self, device, path):
        coll = common.resource(device, path, required=True)
        out = []
        for oid in common.member_ids(coll):
            data = device.redfish.get(oid)
            if isinstance(data, dict) and "error" not in data:
                out.append(data)
        return out

    def firmware_collection_page_size(self):
        return getattr(self, "firmware_page_size", None)

    def netboot_fixed_order(self, device, path):
        return {}

    def netboot_preplan(self, device, path, adapters, filters, family, action):
        return None

    def netboot_plan(self, device, path, system, fixed, options, adapters, filters, family, action, names):
        return None


def firmware_name_lines(device, path=FIRMWARE):
    """AMI-style inventory: ``Name Version`` or ``FirmwareType,Version,State``."""
    rows = []
    for data in _members_static(device, path):
        if data.get("Name") is not None:
            rows.append(
                "{} {}".format(data.get("Name", ""), data.get("Version", ""))
            )
        elif data.get("FirmwareType") is not None:
            rows.append(
                "{},{},{}".format(
                    data.get("FirmwareType", ""),
                    data.get("Version", ""),
                    data.get("State", ""),
                )
            )
    rows.sort()
    return rows


def _firmware_id_version(device, path):
    rows = []
    for data in _members_static(device, path):
        rows.append([data.get("Id", ""), data.get("Version", "")])
    return rows


def _members_static(device, path):
    return [item for _, item in firmware.components(device, path)]
