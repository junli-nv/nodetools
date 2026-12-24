"""Compal HGX systems (reference ``oem/compal/*.cpl``).

Endpoints are pinned to ``Systems/Self`` / ``Managers/BMC`` / ``Chassis/Self``.
"""

from nodetools_runtime.core.fan_profiles import Profile
import re
import time

from nodetools_runtime.core.diagnostics import debug_connection
from nodetools_runtime.errors import NodetoolsError
from nodetools_runtime.errors import TransportError
from nodetools_runtime.subjects import bios
from nodetools_runtime.subjects import common
from nodetools_runtime.subjects import vm
from nodetools_runtime.oem.base import Oem
from nodetools_runtime.oem.base import _body_lines
from nodetools_runtime.oem.base import _jq_r
from nodetools_runtime.oem.vendors.ami.media import AmiVirtualMedia
from nodetools_runtime.oem.base import firmware_name_lines

_SYSTEM = "/redfish/v1/Systems/Self"
_MANAGER = "/redfish/v1/Managers/BMC"
_BIOS_SD = _SYSTEM + "/Bios/SD"
_SEL = _MANAGER + "/LogServices/SEL"
_EVENTLOG = _MANAGER + "/LogServices/EventLog"
_DECODED = _MANAGER + "/LogServices/DecodedLog"
_VM_MANAGER = "BMC"
_VM_IFACE = "CD1"

_BIOS_BASE = {
    "Attributes": {
        "S0Slt3BF3OROM": "Enabled",
        "S1Slt8BF3OROM": "Enabled",
        "RedfishEnable": "Enabled",
        "NumaEnable": "Enabled",
        "VirtualNumaEnable": "Disabled",
    }
}
_BIOS_EXCLUDES = ("BootOrder", "MAPIDS", "UefiPriorities")
_EVENT_TYPE = re.compile(r"Event.*Event_Type")


_FAN_PROFILE = Profile(
    name='compal-hgx', match=(),
    actions={'auto': ((60, 115, 0), (60, 118)),
     'max': ((60, 115, 1), (60, 117, 0, 100), (60, 117, 1, 100), (60, 117, 2, 100), (60, 118))},
    ipmi_timeout=8, ipmi_retries=1,
)


class Compal(AmiVirtualMedia, Oem):
    vm_write_supported = True
    name = "compal"
    family = "hgx"
    fan_profile = "compal-hgx"
    bios_base_preset = True
    fan_chassis = ("Self", "1")
    fan_read_chassis = ("Self",)
    inventory_fixed_caps = ("fan", "psu")
    psu_read_endpoint = ("Self", "modern")
    monitor_preferred_chassis = "Self"

    read_system_id = "Self"
    bootorder_system = "Self"
    bios_system = "Self"
    bootorder_quoted = False
    bootorder_sep = ","
    bootorder_expand = False

    # -- BIOS settings (nodebios.cpl) -----------------------------------
    def power(self, device, action):
        if action != "reseat":
            return super().power(device, action)
        if (device.role != "compute" or device.vars.get("platform") != "hgx"
                or device.vars.get("oem") != "compal"):
            from nodetools_runtime.errors import CapUnsupported
            raise CapUnsupported("Compal full power cycle requires an HGX compute target")
        data = common.resource(device, _SYSTEM, required=True)
        chosen = common.reset_system(device, _SYSTEM, data, ("FullPowerCycle",))
        return [self._label(device, "Accepted " + chosen)]

    def fan_control_profile(self):
        return _FAN_PROFILE

    def bios(self, device, action):
        if action == "base":
            active = common.resource(device, _SYSTEM + "/Bios", required=True)
            controls = bios.base_controls(active.get("Attributes") or {})
            body = bios.stage_flat_base(device, _BIOS_SD, {**_BIOS_BASE["Attributes"], **controls})
            lines = [
                self._label(device, line) for line in _body_lines(body, pretty=True)
            ]
            lines.append(
                self._label(
                    device,
                    "INFO: cycle the node to make the bios settings take effect",
                )
            )
            return lines
        rows = self._bios_rows(device, _BIOS_EXCLUDES, sort=True)
        return [self._label(device, row) for row in rows]

    # -- event log (nodeeventlog.cpl) -----------------------------------
    def eventlog(self, device, action):
        if action in (None, "status"):
            from .sel import read
            return [self._label(device, row) for row in read(device)]
        if action == "clear":
            lines = []
            for log in (_SEL, _EVENTLOG):
                text = self._clear_one(device, log + "/Actions/LogService.ClearLog")
                if text:
                    lines.append(self._label(device, text))
            if device.ipmi:
                try:
                    out = device.ipmi.run("sel", "clear").strip()
                except Exception:  # noqa: BLE001 - best-effort clear
                    out = ""
                lines.extend(self._label(device, line) for line in out.splitlines())
            return lines
        if action == "hmc":
            return self._entry_lines(device, _DECODED)
        return self._entry_lines(device, _SEL)

    def _entry_lines(self, device, log):
        rows = common.log_lines(device, log + "/Entries", sep=" ")
        return [
            self._label(device, _EVENT_TYPE.sub("Event_Type", row)) for row in rows
        ]

    # -- firmware inventory (nodeinventory.cpl) -------------------------
    def firmware_inventory(self, device):
        return [self._label(device, row) for row in firmware_name_lines(device)]

    # -- NIC / MAC inventory (nodemacs.cpl) -----------------------------
    def macs(self, device, action):
        from nodetools_runtime.subjects import firmware
        from nodetools_runtime.oem.base import _jq_r
        system = device.vars.get("system_id") or 'Self'
        base = firmware.link("/redfish/v1/Systems/" + system + "/EthernetInterfaces")
        lines = [self._label(device, "	".join(_jq_r(row.get(key)) for key in
                 ("Id", "MACAddress", "UefiDevicePath")))
                 for _, row in firmware.collection(device, base, required=True)]
        return lines + self.bmc_macs(device)

    # -- virtual media (nodevm.cpl) -------------------------------------
    vm_ready_manager = _MANAGER
    vm_extra_actions = ("enable", "stop")

    def vm(self, device, action, options=None):
        action = (action or "status").strip().lower() or "status"
        if action == "enable":
            _, body = vm.post(
                device,
                _MANAGER + "/Actions/Oem/AMIVirtualMedia.EnableRMedia",
                {"RMediaState": "Enable"},
            )
            lines = _body_lines(body, pretty=True)
            time.sleep(5)
            mgr = common.resource(device, _MANAGER, required=True)
            status = ((mgr.get("Oem") or {}).get("Ami") or {}).get("VirtualMedia", {}).get("RMediaStatus")
            if status is not None and str(status).strip().lower() not in ("enabled", "enable"):
                raise TransportError("remote media did not become enabled")
            lines.append(_jq_r(status))
            return [self._label(device, line) for line in lines]
        if action in ("mount", "insert"):
            _, body = vm.post(
                device,
                self._vm_insert_path(_VM_MANAGER, _VM_IFACE),
                self._vm_cifs_payload(options),
            )
            return self._label_lines(device, _body_lines(body, pretty=True))
        if action in ("eject", "stop"):
            image = vm.image_source(options, "smb", "cifs")[0] if getattr(options, "image", None) else None
            if action == "stop" and image:
                return self._vm_stop(device, options)
            slot = vm.mounted_slot(device, _MANAGER + "/VirtualMedia", image, "No matching Compal image")
            if not slot:
                return [self._label(device, "No mounted image")]
            if not slot[0].endswith("/CD1"):
                raise NodetoolsError("Expected Compal CD1")
            if action == "stop":
                return self._vm_stop(device, options, slot[1])
            _, body = vm.post(device, slot[0] + "/Actions/VirtualMedia.EjectMedia", {})
            return self._label_lines(device, _body_lines(body, pretty=True))
        mgr = common.resource(device, _MANAGER, required=True)
        status = ((mgr.get("Oem") or {}).get("Ami") or {}).get("VirtualMedia", {}).get(
            "RMediaStatus"
        )
        iface = common.resource(device, self._vm_iface_path(_VM_MANAGER, _VM_IFACE))
        row = "RMediaStatus:{},ID:{},NAME:{},Image:{},Inserted:{},ConnectedVia:{},RedirectionStatus:{}".format(
            _jq_r(status),
            _jq_r(iface.get("Id")),
            _jq_r(iface.get("ImageName")),
            _jq_r(iface.get("Image")),
            _jq_r(iface.get("Inserted")),
            _jq_r(iface.get("ConnectedVia")),
            _jq_r(iface.get("RedirectionStatus")),
        )
        return [self._label(device, row)]

    def _vm_stop(self, device, options, mounted=None):
        import requests
        from urllib.parse import unquote

        from types import SimpleNamespace
        _, source = vm.image_source(SimpleNamespace(image=mounted) if mounted else options, "smb", "cifs")
        name = unquote(source.path.rsplit("/", 1)[-1])
        if not name or "/" in name or "\\" in name:
            raise NodetoolsError("Compal stop requires an image file URL")

        url = "https://{}/api".format(device.address)
        session = requests.Session()
        session.verify = False
        user = device.cred("bmc_username") or ""
        password = device.cred("bmc_password") or ""
        debug_connection(getattr(options, "debug", False), "compal:" + device.name,
                         "HTTPS login", device.address, user, password)
        try:
            login = session.post(
                url + "/session",
                data={"username": user, "password": password},
                timeout=20,
            )
            login.raise_for_status()
            token = (login.json() or {}).get("CSRFToken")
            if not token:
                raise TransportError("stop-media: no CSRF token")
            headers = {
                "X-CSRFTOKEN": token,
                "X-Requested-With": "XMLHttpRequest",
                "Origin": url.rsplit("/api", 1)[0],
            }
            resp = session.post(
                url + "/settings/media/remote/stop-media",
                json={
                    "image_name": name,
                    "image_type": 1,
                    "image_index": 0,
                    "image_share_type": "cifs",
                },
                headers=headers,
                timeout=20,
            )
            resp.raise_for_status()
            text = resp.text.strip()
        except (requests.RequestException, ValueError) as exc:
            raise TransportError("stop-media request failed") from exc
        finally:
            session.close()
        return self._label_lines(device, text.splitlines())

    def bmc_macs(self, device):
        """Render every manager interface using this OEM's legacy fields."""
        from nodetools_runtime.subjects import firmware
        manager = device.vars.get("manager_id") or 'BMC'
        base = firmware.link("/redfish/v1/Managers/" + manager + "/EthernetInterfaces")
        from nodetools_runtime.oem.base import _jq_r
        return [self._label(device, '\t'.join(_jq_r(row.get(key)) for key in ('Id', 'MACAddress')))
                for _, row in firmware.collection(device, base, required=True)]
