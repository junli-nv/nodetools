"""Supermicro fixed BIOS network boot order implementation."""
from nodetools_runtime.errors import CapUnsupported
from nodetools_runtime.subjects import common
from nodetools_runtime.subjects.netboot import Plan, entry, label, short_entry, stable_first

SMC_ORDER = "/Oem/Supermicro/FixedBootOrder"

def fixed_order(device, path):
    if not getattr(device.odm, "probe_fixed_boot_order", True):
        return {}
    value = common.resource(device, path + SMC_ORDER)
    return value if isinstance(value.get("UEFINetwork"), list) else {}

class BootPlan(Plan):
    def read_order(self, device):
        data = common.resource(device, self.target, required=True)
        return {key: data.get(key) for key in self.before}

    def request(self):
        return self.after, self.target

    @staticmethod
    def confirmed(actual, expected):
        groups = actual.get("FixedBootOrder")
        return (isinstance(groups, list)
                and [v.split(":",1)[0] for v in groups] == [v.split(":",1)[0] for v in expected["FixedBootOrder"]]
                and actual.get("UEFINetwork") == expected["UEFINetwork"])

    def describe(self, device, order=None, message=None):
        effective = self.after if order is None else order
        rows = [message] if message else ["Planned boot order"]
        rows.append("BIOS boot groups")
        for number, group in enumerate(effective["FixedBootOrder"],1):
            if group.startswith("UEFI Network:"):
                group = "UEFI Network"
            rows.append("  {}. {}".format(number,group))
        rows.append("Network boot order (* matched)")
        for number,value in enumerate(effective["UEFINetwork"],1):
            item = self.entries.get(value)
            name = short_entry(item) if item else self.names.get(value,value)
            mark = "*" if value in self.matched else " "
            rows.append("  {:>2}. {} {}".format(number,mark,name))
        return label(device, rows+self.notes)

def smc_entries(values, options, adapters):
    for index, name in enumerate(values, 1):
        row = entry(str(index), str(name), "", adapters)
        if row:
            matches = [item for item in options if row.mac and row.mac == item.mac and row.family == item.family]
            if len(matches) == 1:
                row.path = matches[0].path
            yield row


def network_before_disk(groups):
    network = [i for i, value in enumerate(groups) if value.startswith("UEFI Network")]
    disk = [i for i, value in enumerate(groups) if value.startswith("UEFI Hard Disk")]
    if len(network) != 1 or len(disk) > 1:
        raise CapUnsupported("cannot identify the BIOS network and disk groups")
    if not disk or network[0] < disk[0]:
        return groups
    result = list(groups)
    result.insert(disk[0], result.pop(network[0]))
    return result


def plan(device, path, system, fixed, options, adapters, filters, family, action, names=None):
    if fixed and isinstance(fixed.get("UEFINetwork"), list):
        groups, order = fixed.get("FixedBootOrder"), fixed["UEFINetwork"]
        rows = list(smc_entries(order, options, adapters))
        selected = [row for row in rows if row.matches(filters, family)]
        if action != "prefer":
            return [row.display() for row in selected]
        if not groups or not selected:
            raise CapUnsupported("no matching PXE entry or BIOS network group")
        before = {"FixedBootOrder": groups, "UEFINetwork": order}
        after = {"FixedBootOrder": network_before_disk(groups),
                 "UEFINetwork": stable_first(order, {int(row.key) - 1 for row in selected})}
        return BootPlan(path + SMC_ORDER, path, before, after,
                    {row.label: row for row in rows}, {row.label for row in selected})

    return None
