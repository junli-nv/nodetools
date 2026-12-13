# BMC remediation and organization migration plan

Authority: [adaptation standard v1.1](BMC-ADAPTATION-STANDARD.en.md);
[Chinese plan](BMC-ADAPTATION-PLAN.md). This plan defines sequencing and exit
criteria, not per-model evidence or certification of untested capabilities.

## Target structure

```text
vendors/<vendor>/
├── server/                 # Server models and shared BMC mechanisms
├── gpu/                    # GPU-server models and shared BMC mechanisms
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

## Stages and exit criteria

1. Freeze registration/model/generation/role, capability, default-path, compatibility,
   sample and gap baselines. Include every NVL compute/switch/power entry.
2. Repair shared contracts: consistent read/write selection, accurate vendor identity,
   read-only boundaries, capability declarations and error propagation. Reproduce
   failures before fixing them.
3. Move implementations under vendors with NVL GB200/GB300 role registrations.
   Keep legacy import compatibility; avoid unrelated endpoint/output/budget changes.
   Share actual common mechanisms. Preserve historical certificate class identities
   where needed without expanding certification or legacy exceptions.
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

## Implemented scope and remaining work

- Moved 35 implementation modules into vendor/protocol namespaces and extracted
  five specific NVL model-role modules. Old hgx/nvl/generic modules are aliases.
- Vendor-first entries account for all three roles under NVL GB200/GB300.
  Distinguish model registrations, vendor fallbacks and missing roles; paths do
  not certify hardware. DGX belongs to NVIDIA; AMI is a protocol fallback.
- Preserve existing registrations, fixed-read declarations, roles and historical
  class identities. Legacy CLI/inventory platform tags remain compatible.
  Archives, certification indexes and checksums remain unchanged.
- Correct read/write selection, six fallback vendor names, read-only action
  boundaries, false fan-control declarations and swallowed IPMI failures.
- Reuse 14 archives, 13 model/firmware combinations and 60 strict replay variants,
  plus registration/role/import/pickle compatibility and CLI partial-failure tests.
- Continue per-model baseline-gap review. BIOS/fan/power controls absent from
  read-only fallbacks are not automatically implemented. Historical special
  controls still need individual budget/readback remediation. Missing physical
  control/activation/interactive/scale evidence remains unverified.

The catalog is an organization/coverage view. Vendor aliases such as DGX do not activate component-model routes; legacy tokens and explicit resource selection have independent regression coverage.
