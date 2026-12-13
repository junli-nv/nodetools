# BMC remediation and organization migration plan

Authority: [adaptation standard v1.2](BMC-ADAPTATION-STANDARD.en.md);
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

Future additions, remediation and refactoring must use `vendors/<vendor>/generic|hgx|nvl`:
- `generic` contains ordinary server models; `hgx` contains confirmed HGX products, not every GPU server.
- `nvl` uses concrete models such as `gb200` and `gb300`, each accounting for `compute_tray`, `nvswitch_tray` and `powershelf`. Create executable entries only for implemented roles; record gaps without empty implementations or invented support.
- Each concrete model has an independent registration and implementation entrypoint. CPU, memory and card differences do not split models. Share protocols/workflows without concrete-model inheritance.
- Delta, Flex, LiteOn and Megmeet are powershelf component suppliers within existing scope. Their implementations belong to their respective vendor NVL powershelf scope, not fabricated compute/switch implementations. Register generations/models only from confirmed information, not all as GB300.
- An NVL system vendor may reference an evidenced component implementation through its powershelf entrypoint. Record product ownership, actual component supplier and BMC stack separately. Do not infer switch/power suppliers from compute vendors or invent assembly bindings. Shared workflows may remain generation-neutral without certifying a particular model.
- Remove old top-level `oem/generic`, `oem/hgx` and `oem/nvl` trees, updating internal imports, tests and active evidence indexes. Keep no directory shells, virtual namespaces or fabricated class module identities. The new standard takes priority. Keep existing usage only where it adds no burden; migrate conflicting interfaces and tests explicitly rather than adding compatibility scaffolding.
- Map active evidence class identifiers one-to-one without expanding certification or legacy exceptions. Preserve raw archives and evidence scope.
- Do not independently rename categories to `server`/`gpu` or change agreed categories, names, hierarchy or support boundaries. Explain reasons, impact and migration, discuss with the user and obtain explicit agreement before such changes. Already-authorized work within these agreements needs no repeated approval.

Directories express code organization, not actual resources, product ownership or capability evidence. Unimplemented categories need no empty directories.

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

## Previous-stage results (historical)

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

## Current cleanup results

- Vendor-local generic/hgx/nvl replaces server/gpu. Existing HGX adapters retain their original product scope; directory placement expands no support.
- Remove old top-level oem/generic, oem/hgx, oem/nvl and compat.py, including class identity overrides. Internal imports, tests and active certification indexes use real paths.
- Remove generation entries that only re-export vendor fallbacks and resulting empty directories. Reuse shared implementations directly while keeping explicit catalog scope. Move the shared LiteOn powershelf implementation out of GB300 instead of claiming a generation-specific implementation.
- Preserve Delta/Flex/LiteOn/Megmeet powershelf roles without invented compute/switch components or unverified assembly bindings.
- All 1190 tests pass, including existing strict archive replay. The built wheel contains no obsolete trees; isolated imports, serialization and CLI help pass.
- 100 adapter/shared classes and functions are unchanged except imports. Registered capabilities remain unchanged; certification data changes only by one-to-one class path migration. Raw archives are untouched.
- The agreed standard governs existing and future code. Remediate existing violations without retaining old implementations or adding unnecessary compatibility layers. Discuss and agree future architecture changes first.
- Directory and compatibility cleanup is complete. Per-model capability, control budget/readback and missing-evidence work remains separately tracked, without whole-model certification claims.
