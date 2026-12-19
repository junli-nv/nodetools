# New model onboarding template

> Target <model or node and role>, scope <revision, firmware or capability>. Follow the [qualification procedure](procedure.en.md). Identify vendor, product, platform, role, firmware and existing adapter. Verify applicable capabilities and list new mappings and replay inputs.

Standard: [BMC adaptation v1.7](../BMC-ADAPTATION-STANDARD.en.md). Default inspection is read-only; power defaults to state only. Controls run under applicable authorization/windows.

Copy before filling in; this file contains no device results.
See the [requirements](../NEW-MODEL-CHECKLIST.en.md) and
[Chinese template](new-model-onboarding.md).

## 1. Scope

| Field | Fill in |
| --- | --- |
| Standard version / clauses / justified exceptions | |
| Product owner / actual component vendor / BMC stack | |
| Product category / NVL model / component role / component model | |
| OEM / actual model / role / platform / generation | |
| CPU / sockets / cores / memory / NICs / storage / cooling topology | |
| BMC / BIOS / NIC firmware and observed layout | |
| Adapter / code commit / date / owner | |
| Read-only / write / interactive / simulated bulk / physical bulk scope | |
| Node count / selector / concurrency / timeout budgets | |
| Restricted raw evidence location (no credentials) | |
| Matching sanitized samples / manifest / checksums / replay | |

Implementation: absent, partial, implemented. Automated: not run, passed, failed.
Hardware states: verified, failed, unverified, unsupported, not applicable.
Blank means unverified. Failed means an executed check found a problem.
Unsupported needs model-specific interface/vendor evidence; not applicable needs
a topology/role reason.

## 2. Capability matrix

Add rows for each action, backend, protocol and layout.
Automated success does not replace hardware acceptance.

| Clause / capability / action / backend / protocol | Implementation | Automated | Hardware reads | Hardware controls/interactive | Physical bulk | Command/evidence/gaps |
| --- | --- | --- | --- | --- | --- | --- |
| Identity / topology / adapter selection | | | | | | |
| Authentication / transport / disconnects / budgets / cleanup | | | | | | |
| Complete fan readings | | | | | | |
| PSU / HSC readings and input/output sources | | | | | | |
| Fan max / auto / restoration | | | | | | |
| Temperature / Absent / inlet / monitor | | | | | | |
| RemoteMedia slots / status | | | | | | |
| RemoteMedia mount / readback / eject / readback (each protocol) | | | | | | |
| BIOS current / pending / registry / base | | | | | | |
| BIOS opt / SPEC CPU provenance and differences | | | | | | |
| BIOS preview / staging / activation / restoration | | | | | | |
| Physical host NIC MAC / port mapping / completeness | | | | | | |
| Current / pending persistent boot order / one-time override | | | | | | |
| Boot-order preview / staging / activation / restoration | | | | | | |
| CAP-POWER State query (default read-only) | | | | | | |
| CAP-POWER On / off (authorized hardware test) | | | | | | |
| CAP-BOOT One-time / network boot | | | | | | |
| Inventory / FRU / firmware reads and upgrades | | | | | | |
| Event logs / BMC accounts / tasks | | | | | | |
| nodeconsole (required for compute) / backend / host output / detach / cleanup | | | | | | |
| OS operations | | | | | | |
| Fixed reads / fallback / explicit resource selection | | | | | | |
| Bulk / failure isolation / incremental results / resources | | | | | | |
| CLI help / debug / examples / regression / delivery | | | | | | |

Record implementation, automated and hardware results independently. Power-state success does not certify on/off.

## 3. Per-capability record (copy for each row)

[TEST-01](../BMC-ADAPTATION-STANDARD.en.md#TEST-01)
- Injected response or fault, actual methods, targets and write count per logical action
- Expected and observed per-node output, process exit code, task state and independent readback
- Example parsing and routing, missing evidence, redundant code removed or retained and why

- Capability/action/backend/protocol and applicable firmware/layout:
- Prerequisites and exact write/reboot authorization:
- Baseline, selected resource, expected readings/units/health:
- Exact command, selectors, concurrency and timeout:
- Expected ordered request paths/count:
- Actual requests, retries, readings, exit status and elapsed time:
- Errors/timeouts/missing data, zeros, alarms, pagination and fallback:
- Automated/read-only hardware/write hardware/physical bulk evidence separately:
- Restoration steps, final configuration and actual-state readback:
- State, gaps and next steps:

HTTP 2xx, acceptance or staging alone does not prove success or activation.

## 4. Capability-specific fields

### Fan and PSU

- Physical count/location/IDs/units and input/output power sources:
- Vendor evidence for cooling mode, minimum percentage, fixed PWM/RPM semantics:
- Same fans' before/after max readings, health and stability criterion:
- Difference between auto and agreed original settings; restoration readback:
- Unavailable/zero/missing readings, alarms and bulk coverage:

### RemoteMedia (copy for each protocol)

- Protocol/vendor evidence, slot and media type:
- Initial occupancy/protection and test image source (no credentials):
- Mount action and exact image identity readback:
- Eject action and final empty-slot readback:
- Evidence other slots, boot overrides and power state were not changed:
- Temporary image service shutdown, credential cleanup and failure-state checks:

### BIOS and SPEC CPU

- Formal result URL/ID, retrieval date and workload:
- CPU/sockets/memory/BIOS/cooling differences from target hardware:
- Vendor attribute documentation, registry, allowed values and dependencies:
- Project NUMA/virtualization policy overrides and reasons:
- Search scope and alternative references if no matching result; retain unverified state:
- Target-workload measurements and OS topology after activation; no unmeasured optimum claim:

| Attribute | Current | base / opt / manual target | Allowed values/source | Policy differences | Staged readback | Active readback |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | |

### MAC queries

| NIC / physical port | Host MAC (sanitize public evidence) | Speed/port mapping | Resource source | Boot entry mapping | Expected/actual count |
| --- | --- | --- | --- | --- | --- |
| | | | | | |

- OEM implementation and vendor format; available model, slot and PCI/BDF:
- Row, field and order comparison of actual NIC/ports with default CLI output; raw evidence:
- Down, zero, null, multiple-address and pagination regressions; expected/observed ports, gaps and unverified scope:
- Evidence separating BMC management, physical host and boot-entry MACs:

- MAC evidence acceptance: per-port evidence map, actual BF3/card-port counts, MAC/PCI/model association, full BootOptions/UEFI paths, default BMC member bodies, and post-sanitization default CLI/nodebootorder comparisons; keep specific gaps in the model manifest.

### Boot order and settings

- Current UEFI/Legacy mode, persistent order, one-time override and pending state:
- Complete BootOptions mapping to disks, NICs/MACs and virtual media:
- Target, preview, preservation of unselected entries, idempotence and allowed values:
- Commit and pending readback; reboot requirement and independent authorization:
- Activation, actual boot outcome and agreed restoration state:

## 5. Acceptance and remaining work

- [ ] Every matrix item has a state; unsupported/not applicable does not hide failures.
- [ ] Paired fan/PSU readings and required bulk coverage are complete.
- [ ] Automated, hardware reads, writes/interactive and physical bulk results are separate.
- [ ] Sanitized samples, manifests, checksums, strict replay and support catalog agree.
- [ ] Fixed/fallback paths, failure isolation, cleanup and help/debug regressions pass.
- [ ] Full pytest and git diff --check pass; commands/results are linked.
- [ ] Actual-state restoration, media, temporary services and credentials are checked.
- [ ] Unactivated settings, unverified capabilities and physical-scale gaps remain explicit.
- [ ] Conclusions are per capability; unmet model-wide gates prevent model-complete claims.

| Remaining/failed item | Scope affected | Evidence | Next action/owner | Acceptance blocked |
| --- | --- | --- | --- | --- |
| | | | | |

- [ ] RemoteMedia switch path/original value: ____; enabled/no-write: ____; disabled/enable/readback: ____; unknown/failure blocking: ____; restoration: ____.
- [ ] Independent model class/registration: ____; shared protocol base: ____; independent capabilities/evidence: ____.

## Standard clause mapping

Map each applicable clause to results; uncovered clauses stay explicit gaps.

[MODEL-01](../BMC-ADAPTATION-STANDARD.en.md#MODEL-01) · [ARCH-01](../BMC-ADAPTATION-STANDARD.en.md#ARCH-01) · [ROUTE-01](../BMC-ADAPTATION-STANDARD.en.md#ROUTE-01) · [CATALOG-01](../BMC-ADAPTATION-STANDARD.en.md#CATALOG-01) · [CAP-MAC](../BMC-ADAPTATION-STANDARD.en.md#CAP-MAC) · [CAP-FAN](../BMC-ADAPTATION-STANDARD.en.md#CAP-FAN) · [CAP-PSU](../BMC-ADAPTATION-STANDARD.en.md#CAP-PSU) · [CAP-POWER](../BMC-ADAPTATION-STANDARD.en.md#CAP-POWER) · [CAP-BIOS](../BMC-ADAPTATION-STANDARD.en.md#CAP-BIOS) · [CAP-CONSOLE](../BMC-ADAPTATION-STANDARD.en.md#CAP-CONSOLE) · [CAP-LOG](../BMC-ADAPTATION-STANDARD.en.md#CAP-LOG) · [CAP-BOOT](../BMC-ADAPTATION-STANDARD.en.md#CAP-BOOT) · [CAP-VM](../BMC-ADAPTATION-STANDARD.en.md#CAP-VM) · [READ-01](../BMC-ADAPTATION-STANDARD.en.md#READ-01) · [WRITE-01](../BMC-ADAPTATION-STANDARD.en.md#WRITE-01) · [WRITE-02](../BMC-ADAPTATION-STANDARD.en.md#WRITE-02) · [WRITE-03](../BMC-ADAPTATION-STANDARD.en.md#WRITE-03) · [TRANSPORT-01](../BMC-ADAPTATION-STANDARD.en.md#TRANSPORT-01) · [BULK-01](../BMC-ADAPTATION-STANDARD.en.md#BULK-01) · [CLI-01](../BMC-ADAPTATION-STANDARD.en.md#CLI-01) · [EVIDENCE-01](../BMC-ADAPTATION-STANDARD.en.md#EVIDENCE-01) · [MAINT-01](../BMC-ADAPTATION-STANDARD.en.md#MAINT-01) · [GOVERN-01](../BMC-ADAPTATION-STANDARD.en.md#GOVERN-01)

### Model module consistency (ARCH-01)

- Model entrypoint and shared base:
- Registered sibling modules and migration scope:
- Registration, certification class paths and test updates:
- Layout checks and full regression results:
