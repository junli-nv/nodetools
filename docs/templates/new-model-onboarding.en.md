# New model onboarding template

Copy before filling in; this file contains no device results.
See the [requirements](../NEW-MODEL-CHECKLIST.en.md) and
[Chinese template](new-model-onboarding.md).

## 1. Scope

| Field | Fill in |
| --- | --- |
| OEM / actual model / role / platform / generation | |
| CPU / sockets / cores / memory / NICs / storage / cooling topology | |
| BMC / BIOS / NIC firmware and observed layout | |
| Adapter / code commit / date / owner | |
| Read-only / write / interactive / simulated bulk / physical bulk scope | |
| Node count / selector / concurrency / timeout budgets | |
| Restricted raw evidence location (no credentials) | |
| Matching sanitized samples / manifest / checksums / replay | |

States: verified, failed, unverified, unsupported, not applicable.
Blank means unverified. Failed means an executed check found a problem.
Unsupported needs model-specific interface/vendor evidence; not applicable needs
a topology/role reason.

## 2. Capability matrix

Add rows for each action, backend, protocol and layout.
Automated success does not replace hardware acceptance.

| Capability / action / backend / protocol | State | Command / expected / actual / evidence | Gap / next step |
| --- | --- | --- | --- |
| Identity / topology / adapter selection | | | |
| Authentication / transport / disconnects / budgets / cleanup | | | |
| Complete fan readings | | | |
| PSU / HSC readings and input/output sources | | | |
| Fan max / auto / restoration | | | |
| Temperature / Absent / inlet / monitor | | | |
| RemoteMedia slots / status | | | |
| RemoteMedia mount / readback / eject / readback (each protocol) | | | |
| BIOS current / pending / registry / base | | | |
| BIOS opt / SPEC CPU provenance and differences | | | |
| BIOS preview / staging / activation / restoration | | | |
| Physical host NIC MAC / port mapping / completeness | | | |
| Current / pending persistent boot order / one-time override | | | |
| Boot-order preview / staging / activation / restoration | | | |
| Power / boot target / network boot | | | |
| Inventory / FRU / firmware reads and upgrades | | | |
| Event logs / BMC accounts / tasks | | | |
| Console / SOL / OS operations | | | |
| Fixed reads / fallback / explicit resource selection | | | |
| Bulk / failure isolation / incremental results / resources | | | |
| CLI help / debug / examples / regression / delivery | | | |

## 3. Per-capability record (copy for each row)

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

- Format, unicast/nonzero/nonbroadcast, uniqueness, empty ports and complete pagination:
- Evidence separating BMC management, physical host and boot-entry MACs:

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
