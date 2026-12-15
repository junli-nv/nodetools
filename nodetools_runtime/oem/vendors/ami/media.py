"""Shared AMI virtual-media protocol used by compatible BMCs."""
import time

from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.subjects import common, vm


def ami_state(device, manager):
    parent = common.resource(device, manager, required=True)
    value = ((parent.get("Oem") or {}).get("Ami") or {}).get("VirtualMedia") or {}
    state = value.get("RMediaStatus")
    if state not in ("Enabled", "Disabled"):
        raise CapUnsupported("BMC did not report a known Remote Media state at " + manager)
    return state


def prepare(device, manager, enable):
    """Only enable a disabled AMI service; require fresh state before mounting."""
    if ami_state(device, manager) == "Enabled":
        return []
    lines = enable()
    vm.fresh(device)
    if ami_state(device, manager) != "Enabled":
        raise TransportError("Remote Media did not become enabled; mount was not attempted")
    return lines


class AmiVirtualMedia:
    # -- virtual media (nodevm) -----------------------------------------
    # GBXX/AMI reference: ``Managers/<id>/VirtualMedia/<CD*|USB*>`` with the
    # ``AMIVirtualMedia.EnableRMedia`` OEM action (reference ``oem/gb200/nodevm``).

    bmc_id = "BMC_0"
    vm_write_supported = False
    vm_protocols = ("smb", "cifs")
    vm_mount_steps = ("enable", "insert")
    vm_eject_action = "eject"
    vm_extra_actions = ("enable",)

    def vm_prepare(self, device, options):
        """Pre-mount contract: return only after this adapter confirms readiness."""
        if "enable" not in self.vm_mount_steps:
            raise CapUnsupported("no virtual media readiness adapter for " + self.name)
        manager = getattr(self, "vm_ready_manager", None)
        if manager is None:
            manager = "/redfish/v1/Managers/" + self._vm_manager_id(device)
        return prepare(device, manager, lambda: self.vm(device, "enable", options))

    @staticmethod
    def vm_empty_detail(parent):
        state = (((parent.get("Oem") or {}).get("Ami") or {}).get("VirtualMedia") or {}).get("RMediaStatus")
        return f" (RMediaStatus={state})" if isinstance(state, str) and state else ""

    def vm(self, device, action, options=None):
        from ...base import _body_lines
        action = (action or "status").strip().lower() or "status"
        if action != "status" and not self.vm_write_supported:
            raise CapUnsupported("virtual media writes unavailable for " + self.name)
        payload = self._vm_cifs_payload(options) if action in ("mount", "insert") else None
        bmc_id = self._vm_manager_id(device)
        vmi = self._vm_interface(device, bmc_id) if action != "enable" else ""
        if action != "enable" and not vmi:
            raise CapUnsupported("No Virtual Media Interface found")
        lines = ["BMC_ID={}, VMI={}".format(bmc_id, vmi)]
        if action == "enable":
            _, body = vm.post(
                device,
                "/redfish/v1/Managers/{}/Actions/Oem/AMIVirtualMedia.EnableRMedia".format(
                    bmc_id
                ),
                {"RMediaState": "Enable"},
            )
            lines += _body_lines(body, pretty=True)
        elif action in ("mount", "insert"):
            _, body = vm.post(
                device, self._vm_insert_path(bmc_id, vmi), payload
            )
            lines += _body_lines(body, pretty=True)
        elif action == "eject":
            _, body = vm.post(device, self._vm_eject_path(bmc_id, vmi), {})
            lines += _body_lines(body, pretty=True)
        else:
            lines += self._vm_ami_status(device, bmc_id, vmi)
        return [self._label(device, line) for line in lines]

    def _vm_ami_status(self, device, bmc_id, vmi):
        from ...base import _body_lines, _jq_r
        data = common.resource(
            device, "/redfish/v1/Managers/{}".format(bmc_id), required=True
        )
        oem = ((data.get("Oem") or {}).get("Ami") or {}).get("VirtualMedia")
        lines = _body_lines(oem, pretty=True) if isinstance(oem, (dict, list)) else []
        time.sleep(1)
        iface = common.resource(device, self._vm_iface_path(bmc_id, vmi))
        lines.append(
            "{}\t{}\t{}".format(
                _jq_r(iface.get("Id")),
                _jq_r(iface.get("ImageName")),
                _jq_r(iface.get("Image")),
            )
        )
        return lines

    def _vm_manager_id(self, device):
        data = common.resource(device, "/redfish/v1/Managers")
        for ident in _member_leaf_ids(data, "Managers"):
            if "HGX" not in ident:
                return ident
        return self.bmc_id

    def _vm_interface(self, device, bmc_id):
        data = common.resource(device, "/redfish/v1/Managers/{}/VirtualMedia".format(bmc_id))
        ids = _member_leaf_ids(data, "VirtualMedia")
        for ident in ids:
            if ident.startswith("CD"):
                return ident
        for ident in ids:
            if ident.startswith("USB"):
                return ident
        return ids[0] if ids else ""

    @staticmethod
    def _vm_iface_path(bmc_id, vmi):
        return "/redfish/v1/Managers/{}/VirtualMedia/{}".format(bmc_id, vmi)

    @staticmethod
    def _vm_insert_path(bmc_id, vmi):
        return "/redfish/v1/Managers/{}/VirtualMedia/{}/Actions/VirtualMedia.InsertMedia".format(
            bmc_id, vmi
        )

    @staticmethod
    def _vm_eject_path(bmc_id, vmi):
        return "/redfish/v1/Managers/{}/VirtualMedia/{}/Actions/VirtualMedia.EjectMedia".format(
            bmc_id, vmi
        )

    def _vm_cifs_payload(self, options):
        image, _ = vm.image_source(options, "smb", "cifs")
        payload = {
            "Image": image,
            "TransferMethod": "Stream",
            "TransferProtocolType": "CIFS",
            "WriteProtected": True,
        }
        for field, option in (("UserName", "vm_user"), ("Password", "vm_password")):
            value = getattr(options, option, None) or None
            if value is not None:
                payload[field] = value
        return payload


def _member_leaf_ids(collection, parent):
    """Last path segment of each member's ``@odata.id`` (``sed 's#/.*/##g'``)."""
    prefix = "/redfish/v1/{}/".format(parent)
    out = []
    for oid in common.member_ids(collection):
        out.append(oid[len(prefix):] if oid.startswith(prefix) else oid.rstrip("/").rsplit("/", 1)[-1])
    return out
