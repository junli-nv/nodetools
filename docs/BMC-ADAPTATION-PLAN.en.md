# BMC remediation and organization migration plan

Authority: [adaptation standard v1.7](BMC-ADAPTATION-STANDARD.en.md);
[Chinese plan](BMC-ADAPTATION-PLAN.md). This plan defines sequencing and exit
criteria, not per-model evidence or certification of untested capabilities.

## Target structure

```text
vendors/<vendor>/
├── generic/                 # Server models and shared BMC mechanisms
├── hgx/                    # HGX models and shared BMC mechanisms
└── nvl/
    ├── common.py           # Vendor workflows and legacy generation fallbacks
    ├── gb200/
    │   ├── compute_tray
    │   ├── nvswitch_tray
    │   └── powershelf
    └── gb300/
        ├── compute_tray
        ├── nvswitch_tray
        └── powershelf
```

Account for all three roles in the registry. Executable entrypoints exist only
for implemented roles; empty slots are unregistered/unverified, not a claim that
products exist or hardware is unsupported. Record product ownership separately
from actual component supplier. Reuse justified cross-vendor component references;
do not invent complete assembly bindings without evidence. Each role uses its
own identity/backend. Protocols are not fictitious system vendors: AMI interfaces
do not imply an AMI-branded machine.

## Agreed organization constraints

Follow ARCH-01 and LAYER-01/DATA-01/INVENTORY-01 in the [standard](BMC-ADAPTATION-STANDARD.en.md). Preserve [GB300 validation history](NVL-VALIDATION.en.md). Prior results live in [migration history](history/MIGRATION-HISTORY.en.md).

## Stages and exit criteria

1. Freeze registration/model/generation/role, capability, default-path, compatibility,
   sample and gap baselines. Include every NVL compute/switch/power entry.
2. Repair shared contracts: consistent read/write selection, accurate vendor identity,
   read-only boundaries, capability declarations and error propagation. Reproduce
   failures before fixing them.
3. Move implementations under vendors with NVL GB200/GB300 role registrations.
   Remove legacy top-level imports and identity aliases; use generic/hgx/nvl inside vendors.
   Avoid unrelated endpoint/output/budget changes. Map active certificate identities
   one-to-one without expanding certification or legacy exceptions.
4. Replay all existing archives for exact requests and complete results. Add registry,
   selection and partial-failure regressions. Keep archives/checksums unchanged;
   directory changes do not require recapturing all machines.
5. Separate remaining sample/interface/control/activation/interactive/physical-scale
   gaps. Default to reads and power-state queries; capture or authorize live testing
   only for uncovered scope.
6. Deliver after full pytest and diff checks. Report migrated vendor/role scope,
   replay samples/results, compatibility and unverified scope before commit/push.

## NVL coverage checks

- Every registered NVL model lists compute_tray, nvswitch_tray and powershelf slots.
- Preserve NVIDIA switch, Delta/LiteOn/Flex/Megmeet shelf and all compute entrypoints.
- Unmatched models use restricted fallbacks, never inherited compute writes.
- Separate roles, explicit resource IDs, BMC and NVOS/OS credentials/interfaces.
- Do not register NVSwitch fan commands; retain PSU/HSC topology policy.
- Compare registrations/capabilities/replays; gaps must not disappear or become passes.
- Apply the same workflow to future additions; documentation is not code/hardware proof.

## Ongoing operation

Future additions/remediation must reference standard clauses, update registrations
and capability/evidence scope, reuse saved samples first and follow the checklist.
Structural migration does not complete every model's baseline functionality.
Track failed/missing-evidence work without inventing hardware or scale acceptance.

## Current v1.7 implementation

- Keep full powershelf implementations/layouts independently in SMC/Wistron/Lenovo GB300 model directories. Remove shared protocol adapters and cross-vendor powershelf adapter objects.
- Common caps/subjects/transport contain no vendor implementation imports. Move HPE accounts, Dell racadm and NVIDIA NVOS into vendor trees. SMC/Aivres boot plans and firmware paging implement explicit common interfaces.
- Colocate BIOS and Redfish material under docs/hardware, retaining source identity, confirmed product ownership, original responses, all checksums, replay contracts and evidence gaps.
- Maintain only inventory.example.ini, with vendor/model groups, the three NVL roles, separate BMC/NVOS credentials, read examples and explicit unresolved component placeholders.
- Update both READMEs, developer guides, standard v1.7, checklists and templates together. Check local links, example parsing/routing, unchanged payloads, all replay coverage and built-package imports.
- Role prefixes remain node*=compute, nvsw*=NVL NVSwitch, ps*=NVL powershelf. Historical GB300 verification remains SMC/Wistron/Lenovo only; this reorganization adds no hardware certification or requirement to repeat unavailable tests.

Track compute nodeconsole acceptance separately under CAP-CONSOLE. Record blocked backends and missing interactive evidence.
