# New model onboarding checklist

Apply to new models, generations, roles and firmware revalidation.
Check matching hardware samples first; never inherit another model's certification.
[Chinese checklist](NEW-MODEL-CHECKLIST.md).

Copy the [blank template](templates/new-model-onboarding.en.md) when needed by the task.
Do not automatically create a hardware report.

Record each command/action/backend/protocol:
`capability | status | model/firmware/layout | command/selector/concurrency |
expected/actual rows and requests | evidence/replay | restoration | gaps/next step`.

States: verified (matching hardware, readback and automated evidence);
failed (an executed check or restoration did not meet requirements; preserve failure evidence);
unverified (missing access/equipment/image/scale/readback);
unsupported (model-specific vendor/interface evidence);
not applicable (documented role/topology reason).
Report automated, hardware reads, hardware writes/interactive and physical bulk separately.

## Required review

- Identity: actual OEM/model, role/generation, CPU, BMC/BIOS, topology and adapter selection.
- Transport: defaults/overrides, resource IDs, credentials, auth failure,
  disconnects, deadlines and cleanup. No site secrets in Git.
- Paired fan/PSU: complete physical counts, units, zeros, alarms and missing data;
  distinguish input/output watts and NVL HSC proxies; retain NVSwitch fan exceptions.
- Fan control: research vendor and actual interfaces. Separate cooling modes,
  minimum percentage and fixed PWM/RPM. Test max/auto, the same fans and restoration.
- Temperature/inlet/monitor: complete IDs, Absent states, zeros and genuine sources.
- RemoteMedia: review every model's slots/types/actions. Test each protocol with
  mount/status/eject/status, image identity, credentials, occupied-slot protection,
  errors/timeouts and cleanup. Do not replace media or change boot/reboot state.
- BIOS: current/pending/settings/registry; separate base/opt/manual. Research formal
  SPEC CPU submissions with URLs/result IDs and CPU/memory/firmware/workload differences.
  Record policy overrides; no universal-optimality or GPU-performance claims.
  Validate preview, supported values, idempotence, staging and complete readback.
  After authorized activation verify OS topology; staging is not activation.
  Intel SNC disabled; AMD NPS1 with L3 Cache as NUMA disabled; CPU virtualization disabled.
- MAC query: independently verify physical NIC/port mapping, complete count, valid
  nonzero/nonbroadcast unique addresses, multiple NICs, empty ports, missing/duplicate
  data, pagination and explicit selection. Distinguish BMC, host and BootOptions sources.
- Boot order/settings: independently read current/pending persistent order, one-time
  overrides and UEFI/Legacy mode. Map entries to disks, NIC ports/MACs and virtual
  media; check validity, duplicates, counts and pagination. Test preview, target/value
  validation, preservation of unselected entries, idempotence, staging and full readback.
  Verify activation/restoration after an authorized reboot. Staging and one-time boot
  do not prove persistent activation. Do not change the live boot path during review.
- Other commands: power, boot/order/netboot, inventory/FRU/firmware, logs, accounts,
  tasks, console/SOL and OS operations. Queries do not certify upgrades or SOL.
- Fixed reads: exact default requests/rows through production Runner; missing/wrong
  IDs/units/nonfinite/incomplete pages, explicit selection and scoped fallback.
- Bulk: paired fan/PSU, requested selectors/concurrency, slow/failed-node isolation,
  queued budgets, deadlines, closed transports and incremental per-node evidence.
  Report counts/requests/time/process resources; never silently reduce concurrency.
- Delivery: runnable help/debug examples, inventory, bilingual docs, sanitized model
  archives/schema-2 index/manifests/checksums/strict replay and synchronized
  certification/support catalogs. Run full pytest and git diff --check.

## Acceptance and authorization

The checklist does not authorize writes. Finish reviewable code/previews/reads before
requesting concrete write approval. Record authorization and restore agreed state,
including media, temporary services and pending settings. Keep gaps unverified.
One node or simulated bulk does not certify physical scale. Missing matching archives,
required paired coverage or bulk evidence blocks model-complete/release claims.
Commit/push only within task authorization.

- [ ] RemoteMedia: pre-mount readiness; enabled/no-write; disabled/vendor enable/readback; unknown/failure blocks insert; live service/slot checks where no separate switch exists; global configuration impact/restoration.
- [ ] Independent model class/registration; shared protocols are allowed, inheritance of another concrete model or its certification is not.

- [ ] Distinguish a configured RemoteMedia flag from active service; record ResetRequired/pending settings. Block insertion while pending, including later invocations where the flag already reads true.
