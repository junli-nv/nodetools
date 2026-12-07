"""CPU identity and scoped path checks shared by OEM BIOS profiles."""

import re

from ..errors import CapUnsupported
from ..subjects import common


def child_path(path, parent):
    if (not isinstance(path, str) or not path.startswith(parent + "/")
            or not re.fullmatch(r"/[A-Za-z0-9_.~/-]+", path)
            or any(part in ("", ".", "..") for part in path[1:].split("/"))):
        raise CapUnsupported("BIOS opt requires a local child resource of " + parent)
    return path


def cpu_vendor(data):
    text = " ".join(str(data.get(key) or "") for key in ("Manufacturer", "Model")).lower()
    intel = bool(re.search(r"\bintel\b|genuineintel", text))
    amd = bool(re.search(r"\bamd\b|advanced micro devices|authenticamd", text))
    if intel and amd:
        return "ambiguous"
    architecture = data.get("ProcessorArchitecture", data.get("Architecture"))
    if architecture is not None and architecture not in ("x86", "x86-64", "x86_64"):
        return "other"
    return "amd" if amd else "intel" if intel else None


def processor_vendor(device, system_path, system, legacy=False):
    summary = system.get("ProcessorSummary") or {}
    if not isinstance(summary, dict):
        raise CapUnsupported("Cannot identify CPU vendor for BIOS opt")
    vendor = cpu_vendor(summary)
    if vendor is None:
        advertised = system.get("Processors")
        if advertised is None and legacy:
            # Existing model evidence establishes Intel CPUs on these layouts.
            return "intel"
        if advertised is None:
            raise CapUnsupported("Cannot identify CPU vendor for BIOS opt")
        path = advertised.get("@odata.id") if isinstance(advertised, dict) else None
        path = child_path(path, system_path)
        collection = common.resource(device, path, required=True)
        members = collection.get("Members")
        if (not isinstance(members, list) or not members
                or collection.get("Members@odata.nextLink")
                or collection.get("Members@odata.count", len(members)) != len(members)):
            raise CapUnsupported("BIOS opt requires complete CPU identification")
        vendors, seen = [], set()
        for member in members:
            oid = member.get("@odata.id") if isinstance(member, dict) else None
            oid = child_path(oid, path)
            if oid in seen:
                raise CapUnsupported("BIOS opt requires unique processor resources")
            seen.add(oid)
            cpu = common.resource(device, oid, required=True)
            if (cpu.get("Status") or {}).get("State") == "Absent":
                continue
            if cpu.get("ProcessorType", "CPU") != "CPU":
                continue
            vendors.append(cpu_vendor(cpu))
        vendor = "intel" if vendors and all(v == "intel" for v in vendors) else (
            "amd" if vendors and all(v == "amd" for v in vendors) else "ambiguous")
    return vendor


def require_intel(device, system_path, system, legacy=False):
    vendor = processor_vendor(device, system_path, system, legacy)
    if vendor == "amd":
        raise CapUnsupported("SMC AMD BIOS opt is not implemented; Intel settings are not applicable. "
                             "Use nodebios NODE --set KEY=VALUE for manual settings.")
    if vendor != "intel":
        raise CapUnsupported("BIOS opt requires a positively identified Intel CPU")
