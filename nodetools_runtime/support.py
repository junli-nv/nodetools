"""Inventory configuration catalog, with adapter and hardware evidence separated."""

import json
from pathlib import Path

from . import model, oem
from .oem.catalog import ROLE_NAMES


def records():
    rows = {}
    def add(platform, vendor, role, generation, product="*", firmware="", capability=None):
        key = (platform, vendor, role, generation, product, firmware)
        row = rows.setdefault(key, dict(platform=platform, oem=vendor, role=role,
            generation=generation, model=product, firmware=firmware,
            status="adapter_only", verified_capabilities=[]))
        if capability:
            row["status"] = "hardware_verified"
            if capability not in row["verified_capabilities"]:
                row["verified_capabilities"].append(capability)
    for platform, vendor, role, generation in oem._PLATFORM_MODULES:
        add(platform, vendor, role, generation or "unknown")
    for vendor, data in oem.VENDORS.items():
        for generation, slots in data["nvl"].items():
            for role, slot in ROLE_NAMES.items():
                if slots.get(slot) is not None:
                    add("nvl", vendor, role, generation)
    aliases = {"giga": "gigabyte", "gb200": "nvidia"}
    for vendor, adapter in oem._MODULES.items():
        add(adapter.family, aliases.get(vendor, vendor), "compute", "unknown")
    for vendor, role in oem._ROLE_MODULES:
        add("nvl", vendor, role, "unknown")
    for (vendor, product), platform in model._MODEL_PLATFORMS.items():
        if platform == "generic":
            add(platform, vendor, "compute", model._MODEL_GENERATIONS[(vendor, product)],
                oem._GENERIC_READ_MODELS[(vendor, product)].product_name)
    evidence = Path(__file__).with_name("support-evidence.json")
    for record in json.loads(evidence.read_text()):
        cfg = record["configuration"]
        add(cfg["platform"], cfg["oem"], cfg["role"], cfg["generation"],
            record["model"], record["bmc_firmware"], record["capability"])
    for row in rows.values():
        row["verified_capabilities"].sort()
    return sorted(rows.values(), key=lambda r: tuple(str(r[k]) for k in
                  ("platform", "oem", "generation", "model", "firmware", "role")))


def show(args):
    rows = [r for r in records()
            if (not args.platform or r["platform"] == args.platform)
            and (not args.oem or r["oem"] == args.oem.lower())]
    if args.json:
        print(json.dumps(rows, indent=2))
    elif args.examples:
        from .inventory import CREDENTIALS
        from .oem.catalog import COMPONENT_SUPPLIERS
        print("[all:vars]")
        for field in CREDENTIALS:
            print(field + "=CHANGE_ME")
        seen = set()
        for row in rows:
            vendor, platform, role = row["oem"], row["platform"], row["role"]
            if vendor in COMPONENT_SUPPLIERS:
                continue
            if platform == "nvl":
                platform = row["generation"]
                if platform not in ("gb200", "gb300"):
                    continue
            key = (vendor, platform, role, row["model"])
            if key in seen:
                continue
            seen.add(key)
            label = f"example{len(seen):02d}"
            print(f"\n# {row['model']} ({row['status']})")
            print(f"[{label}]\n{label}-01 host=192.0.2.{len(seen)}")
            print(f"[{label}:vars]\noem={vendor}\nplatform={platform}\nrole={role}")
            if row["model"] != "*":
                print("system_model=" + row["model"])
    else:
        print("PLATFORM OEM ROLE GENERATION MODEL | FIRMWARE | STATUS | VERIFIED CAPABILITIES")
        for row in rows:
            print("{platform} {oem} {role} {generation} {model} | {firmware} | {status} | ".format(**row) +
                  ",".join(row["verified_capabilities"]))
        print("\nunknown = discovery, not a certified generation. adapter_only does not certify any model.")
        print("Use --examples for inventory sections; do not combine values from unrelated rows.")
    return 0 if rows else 1
