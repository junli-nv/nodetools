"""Aivres/KAYTUS BIOS NetworkBbsPriority implementation."""
from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.subjects import common
from nodetools_runtime.subjects.netboot import Plan, entry, label, short_entry, reference, stable_first

AIVRES_BBS = "NetworkBbsPriority"

class BootPlan(Plan):
    def read_order(self, device):
        pending = common.resource(device, self.target, required=True).get("Attributes") or {}
        if set(pending)-{AIVRES_BBS}:
            raise TransportError("unrelated BIOS settings are pending")
        if AIVRES_BBS in pending:
            return {AIVRES_BBS:pending[AIVRES_BBS]}
        active=common.resource(device,self.system+"/Bios",required=True).get("Attributes") or {}
        return {AIVRES_BBS:active.get(AIVRES_BBS)}

    def request(self):
        return {"Attributes":self.after}, self.system+"/Bios"

    def describe(self, device, order=None, message=None):
        effective=self.after if order is None else order
        rows=[message] if message else ["Planned boot order"]
        rows.append("Network boot order (* matched)")
        for number,item in enumerate(effective[AIVRES_BBS],1):
            value=str(item["BootOptionNumber"])
            key=reference(value)
            selected=self.entries.get(key)
            name=short_entry(selected) if selected else self.names.get(key,value)
            mark="*" if key in self.matched else " "
            rows.append("  {:>2}. {} {}".format(number,mark,name))
        return label(device,rows+self.notes)

def plan(device, system, adapters, filters, family, action):
    bios = system + "/Bios"
    active = (common.resource(device, bios).get("Attributes") or {}).get(AIVRES_BBS)
    if not isinstance(active, list):
        return None
    if action == "prefer" and not getattr(device.odm, "network_bbs_write", False):
        raise CapUnsupported("persistent KAYTUS network boot order is unavailable for this model")

    def entries(order):
        return [entry(str(item.get("BootOptionNumber", "-")), item.get("DescriptionName") or "",
                      item.get("DevicePath") or "", adapters) if isinstance(item, dict) else None
                for item in order]

    if action in ("prefer", "status"):
        pending = common.resource(device, bios + "/Settings", required=action == "prefer").get("Attributes") or {}
    else:
        pending = {}
    if action != "prefer":
        rows = [row.display() for row in entries(active) if row and row.matches(filters, family)]
        if isinstance(pending.get(AIVRES_BBS), list) and pending[AIVRES_BBS] != active:
            staged = [row.display() for row in entries(pending[AIVRES_BBS])
                      if row and row.matches(filters, family)]
            if staged:
                rows += ["Pending PXE order (applies after reboot)", *staged]
        return label(device, rows or ["No matching PXE entries"])

    if set(pending) - {AIVRES_BBS}:
        raise CapUnsupported("unrelated BIOS settings are pending")
    order = pending.get(AIVRES_BBS, active)
    if not isinstance(order, list) or not all(isinstance(item, dict) and
                                              isinstance(item.get("BootOptionNumber"), int)
                                              for item in order):
        raise CapUnsupported("invalid KAYTUS network boot order")
    ids = [str(item["BootOptionNumber"]) for item in order]
    if len(set(ids)) != len(ids):
        raise CapUnsupported("duplicate KAYTUS boot option numbers")
    rows = entries(order)
    selected = {i for i, row in enumerate(rows) if row and row.matches(filters, family)}
    if not selected:
        raise CapUnsupported("no matching PXE entry")
    names = {key: item.get("DescriptionName") or key for key, item in zip(ids, order)}
    return BootPlan(bios + "/Settings", system, {AIVRES_BBS: order},
                {AIVRES_BBS: stable_first(order, selected)},
                {row.key: row for row in rows if row}, {ids[i] for i in selected},
                names)
