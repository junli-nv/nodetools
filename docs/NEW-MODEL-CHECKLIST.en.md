# New model onboarding and existing-model review checklist

Normative source: [BMC adaptation standard v1.7](BMC-ADAPTATION-STANDARD.en.md);
[Chinese checklist](NEW-MODEL-CHECKLIST.md).
Applies to new models, existing implementation cleanup and firmware review.
The standard defines gates; this checklist maps execution to its clauses.
Use the [blank template](templates/new-model-onboarding.en.md) when requested;
do not automatically create a hardware report.

## Execution stages

1. Check model, role, firmware, samples and scope; review implementation,
   automated coverage and gaps.
2. Default to read-only hardware inspection: MAC, fans, PSU/HSC, power state
   and available BIOS/log/boot/media queries. Truly read-only previews are allowed.
   Do not default to on/off, fan control, BIOS/boot changes, media mount,
   log clear, reset or upgrade.
3. Run controls/interactive checks under existing task authorization; establish
   missing scope separately and do not request existing approval again.
   Missing permission/windows leave actions untested, not production interrupted.
4. Report structure, baseline/enhancements, automated/hardware/physical bulk
   evidence and restoration separately. Read success is not control success;
   missing paired/required bulk evidence blocks whole-model-complete claims.

- [ ] When a [Shell prototype](DEVELOPMENT.en.md#shell-prototype) is available, confirm expected output and record same-input differences and regression results.

## Clause mapping

| Standard clause | Inspection |
| --- | --- |
| [MODEL-01](BMC-ADAPTATION-STANDARD.en.md#MODEL-01) | Check reported model/aliases, firmware, role, topology and controllers; configurations do not split models. |
| [ARCH-01](BMC-ADAPTATION-STANDARD.en.md#ARCH-01) | Independent model entrypoint and declared scope/capabilities; share vendor workflows, not another concrete model. |
| [ROUTE-01](BMC-ADAPTATION-STANDARD.en.md#ROUTE-01) | Check consistent read/write selection, explicit IDs, cache conflicts and scoped fallback. |
| [CATALOG-01](BMC-ADAPTATION-STANDARD.en.md#CATALOG-01) | Account for required/expected/enhancement and other existing capabilities; keep every gap explicit. |
| [CAP-MAC](BMC-ADAPTATION-STANDARD.en.md#CAP-MAC) | OEM-owned fields and format; check each actual NIC/port MAC, identifying fields, management source, order and pages. Compare real CLI output with raw or legacy evidence; cover Down, zero and null values; record gaps. Check per-port evidence and capture fields against [MAC snapshot collection and acceptance](DEVELOPMENT.en.md#mac-snapshot-collection-and-acceptance). |
| [CAP-FAN](BMC-ADAPTATION-STANDARD.en.md#CAP-FAN) | Read readings/health/configuration by default; authorized max/auto, stable readback and agreed restoration separately. Verify fixed model units, missing RPM with PWM still present and all channels with `--details`. |
| [CAP-PSU](BMC-ADAPTATION-STANDARD.en.md#CAP-PSU) | Pair with fan checks; identify physical PSU versus HSC proxies; unknown is not healthy. |
| [CAP-POWER](BMC-ADAPTATION-STANDARD.en.md#CAP-POWER) | Default is state query only; separate on/off implementation, automated tests and hardware evidence. |
| [CAP-BIOS](BMC-ADAPTATION-STANDARD.en.md#CAP-BIOS) | Read current/pending/registry and read-only preview; authorize settings/activation; retain SPEC CPU provenance. |
| [CAP-CONSOLE](BMC-ADAPTATION-STANDARD.en.md#CAP-CONSOLE) | `nodeconsole` Required for compute. Record backend, authenticated serial entry, observed host output, local detach and cleanup. A BMC prompt alone is insufficient. |
| [CAP-LOG](BMC-ADAPTATION-STANDARD.en.md#CAP-LOG) | Query sources, complete pages, time/severity and valid empty logs; clear separately. |
| [CAP-BOOT](BMC-ADAPTATION-STANDARD.en.md#CAP-BOOT) | Inspect persistent/pending/one-time boot; separately authorize modification, reboot activation and restoration. |
| [CAP-VM](BMC-ADAPTATION-STANDARD.en.md#CAP-VM) | Inspect service/slots; authorized mounting checks active readiness and occupancy, with per-protocol verification/cleanup. |
| [READ-01](BMC-ADAPTATION-STANDARD.en.md#READ-01) | Use production Runner/CLI for exact paths/counts, configuration, units, zero/missing values, pages and fallback. |
| [WRITE-01](BMC-ADAPTATION-STANDARD.en.md#WRITE-01) | Record read-only scope and existing authorization; unauthorized controls remain untested; no repeated approval. |
| [WRITE-02](BMC-ADAPTATION-STANDARD.en.md#WRITE-02) | Regress prerequisites, idempotence, conflicts, partial success and restoration; hardware execution needs applicable authorization. |
| [TEST-01](BMC-ADAPTATION-STANDARD.en.md#TEST-01) | Trace actual writes through the CLI and HTTP client. Check failures, exit codes, examples, coverage gaps and redundant code. |
| [WRITE-03](BMC-ADAPTATION-STANDARD.en.md#WRITE-03) | Cover tasks/stale cache/lost responses/staging versus activation; no blind rewrite or deadline bypass. |
| [TRANSPORT-01](BMC-ADAPTATION-STANDARD.en.md#TRANSPORT-01) | Separate backends/credential routing; classify permission/license/configuration/faults; check closure/redaction. |
| [BULK-01](BMC-ADAPTATION-STANDARD.en.md#BULK-01) | Check requested selectors/concurrency, paired fan/PSU, isolation, queued budgets, incremental evidence and real scale. |
| [CLI-01](BMC-ADAPTATION-STANDARD.en.md#CLI-01) | Check syntax, read-only defaults, exit status, help/debug, structured output and compatibility. |
| [EVIDENCE-01](BMC-ADAPTATION-STANDARD.en.md#EVIDENCE-01) | Record implementation/automated/read/control-interactive/physical-bulk independently; match samples, index, checksums and replay. |
| [MAINT-01](BMC-ADAPTATION-STANDARD.en.md#MAINT-01) | Review firmware compatibility, cross-model regressions, degradation and legacy evidence gaps. |
| [GOVERN-01](BMC-ADAPTATION-STANDARD.en.md#GOVERN-01) | Record standard version, justified exceptions and remediation; synchronize languages, full pytest, diff checks and delivery scope. |
| [LAYER-01](BMC-ADAPTATION-STANDARD.en.md#LAYER-01) | Check common/vendor boundaries and independent product powershelf implementations. |
| [DATA-01](BMC-ADAPTATION-STANDARD.en.md#DATA-01) | Verify vendor/model evidence indexes, immutable payload hashes and strict replays. |
| [INVENTORY-01](BMC-ADAPTATION-STANDARD.en.md#INVENTORY-01) | Parse the single example, check vendor/role routing and update related documents together. For live checks, verify [default inventory loading](DEVELOPMENT.en.md#live-inventory) from the repository root without `-i`, or document the override. |

## Records and conclusions

Add rows by capability/action/backend/protocol/firmware/layout. Record implementation,
automated regression, read-only hardware, control/interactive hardware, physical bulk,
commands/expected/actual results, exact requests/readings/time, evidence, restoration,
gaps and next steps separately.

Hardware states: verified, failed, unverified, unsupported, not applicable.
Blank means unverified. Preserve failures; unsupported/not-applicable needs evidence.
Permission/license/configuration prerequisites are not automatically unsupported.
Power may say: state hardware verified; on/off implemented and automated tests passed;
control hardware untested. Reuse evidence only in matching model/firmware/layout scope,
without repeating on/off on every machine.

Redact published samples and trace restricted raw records to code revisions.
Also catalog other implemented temperature/power/accounts/upgrades/tasks/SOL capabilities.
This checklist grants no writes/transfers and does not relabel historical gaps as passes.

Migration: [plan](BMC-ADAPTATION-PLAN.en.md). Account for each vendor/NVL model/role, actual component supplier, compatibility and samples.

Check LAYER-01 common/vendor boundaries, DATA-01 evidence indexes/checksums and INVENTORY-01 parser/role examples in the same change.

- [ ] [ARCH-01](BMC-ADAPTATION-STANDARD.en.md#ARCH-01): list sibling product modules, migrate them and registration/evidence references consistently, and run test_model_module_layout.py plus the full suite.

### nodeinventory --gpu-identity

For GPU identity replay, retain the Systems Processors collection and each GPU Id, SerialNumber, UUID and PartNumber. When UUID is absent, capture the resource referenced by Links.PCIeDevice. Compare with the installed GPU count and distinguish absent fields from missing responses.

## Batch log analysis

For new models and output changes, review filters in legacy scripts and comments. Update both language editions with Shell examples for the vendor, role and actual fields. Test missing components, fleet-wide faults, normal variation and collection failures with sanitized logs or snapshots. Document threshold scope. Keep bak vendor-neutral.

[Batch log analysis](LOG-ANALYSIS.en.md)
