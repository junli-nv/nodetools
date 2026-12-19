# Architecture migration history

This page records the conditions, implementation scope and conclusions of each migration stage. See [later SMC/Wistron hardware records](../HARDWARE-VALIDATION.en.md) and the [current evidence overview](../SUPPORTED_PLATFORMS.md#refactor-acceptance).

Preserved stage records; superseded layouts, test counts and future-tense statements apply to that stage only. Current rules: [standard](../BMC-ADAPTATION-STANDARD.en.md). Current work: [plan](../BMC-ADAPTATION-PLAN.en.md).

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


### Previously validated GB300 products and role baseline

SMC, Wistron and Lenovo are the previously validated GB300 system vendors;
other system vendors have not been validated by the operator.
Keep compute_tray, nvswitch_tray and powershelf under each vendor's
`vendors/<vendor>/nvl/gb300/`. Component suppliers are not separate system products.
Delta, LiteOn, Flex and Megmeet supply components; maintain independent product powershelf implementations,
while product entrypoints, role ownership and validation history stay under the GB model.

The [fixed migration baseline](../NVL-VALIDATED-BASELINE.json) preserves existing role validation.
Historical development notes, inventory examples and commits establish Wistron with
Delta NVIDIA_PMC 3.1.6 and NVIDIA N5500_LD 88.0002.1961.
Continue recovering SMC/Lenovo association details from source records.
Existing role-validation conclusions retain their recorded scope.
The baseline records historical role validation; capability acceptance is
maintained separately by model, firmware, action and backend.

`product_vendor` records the system product owner; `oem` remains the managed
component's actual supplier. A Wistron GB300 shelf uses product_vendor=wistron,
oem=delta; its switch uses product_vendor=wistron, oem=nvidia.
Resolve product roles using actual component identity, never compute-vendor guesses.
Selectable code variants do not assert that every supplier was tested in that product.

The three original hardware environments are unavailable. Reuse saved snapshots,
NVOS and control records offline to regress exact requests, complete readings,
actions and restoration. Do not require repeated hardware validation for migration.
Record new or previously uncovered functionality separately, and retain prior
validation within its recorded scope. Audit the correspondence between source
records, product roles, actual implementations and regression results.


## Previous GB300 role-restoration stage

- Restore compute_tray/nvswitch_tray/powershelf entries for SMC, Wistron and Lenovo GB300.
- Preserve the operator-confirmed historical validation baseline independently from per-capability certificates. Other system vendors gain no validation.
- Recover Wistron's Delta NVIDIA_PMC and NVIDIA N5500_LD associations from existing records. SMC/Lenovo component-association details remain explicitly under historical recovery; do not invent completed provenance.
- Select managed components by actual oem with explicit product_vendor ownership. Keep independent model-owned powershelf implementations without separate supplier system-product trees.
- All 1234 tests pass, including archived replay and product-entrypoint component request contracts. Isolated wheel layout, selection, serialization and CLI help pass.
- Original archives/support evidence remain unchanged; active certificate class paths migrate one-to-one. No new GB300 hardware testing is required for this migration.
