# nodetools development requirements

> **Mandatory certification gate: no matching real-device sample, no completed acceptance.**
> Check samples FIRST during platform audits. Every new certification or
> revalidation needs evidence for its OEM, role, platform, generation, actual
> BMC-reported model, firmware and observed layout. Commit and push sanitized
> archives, model manifests, the index, SHA256SUMS and executable replays with
> the acceptance change. Keep source node, capture time, code commit and raw
> evidence in restricted records. IPMI, NVOS and writes need separate evidence;
> Redfish snapshots cannot replace it. missing_archives/replay_gaps are unresolved
> work, even when tests permitting documented gaps pass. Legacy working code is
> not certification. Never substitute another platform's samples. Close gaps
> only after collection, sanitization review, checksum validation and replay.


## Read before changing device behavior

Start with [docs/README.md](docs/README.md), then read the relevant OEM adapter and both:
- docs/DEVELOPMENT.md: "公共框架与厂商适配" and "所有管理命令的端点选择".
- docs/DEVELOPMENT.en.md: "Shared framework and vendor adapters" and
  "Endpoint selection for all management commands".

Preserve the shared CLI, adapter, output, credential and transport contracts.
Keep model-specific paths, interpretation and firmware scope in the OEM adapter.
Explain and regression-test any new shared extension point.

## Direct reads are a certification requirement

For a known platform/OEM/role/generation and verified capability:
1. Try its verified fixed endpoint set first. A successful normal read must not
   query the service root, Managers, Systems or unrelated collections merely
   to rediscover information already supplied by inventory.
2. Fall back only after the fixed path set is unavailable or fails validation.
   Keep discovery scoped to the requested capability. Preserve explicit
   system_id, manager_id and chassis_id selection. Explicit --no-cache and
   write-time identity/safety checks retain their documented semantics.
3. Validate resource identity, units, complete expected readings and zero values.
   Do not accept partial or misidentified data just to remain on the fast path.
4. Record per-capability evidence in docs/certified-reads.json: actual model and
   firmware, configuration, exact normal request paths/count, expected rows,
   fallback behavior and the matching automated fixture.
5. Test the normal path through runtime.Runner, including build_device and
   adapter selection. Mock transport only; assert the exact ordered requests.
   Test missing/invalid direct resources and explicit resource selection.
6. Never equate "generic discovery returned values" with model certification.
   Certification is per capability and firmware. The legacy_unreviewed list is
   a baseline audit exception, not certification; do not expand it for new work.
   Add executable contracts for new fixed-read declarations. List remaining capabilities
   and writes as unverified until independently implemented and validated.

Exercise the normal CLI defaults with a representative inventory. An OEM default
that already identifies a verified resource must work without an extra per-command
override. Treat extra startup discovery or a changed normal request order as a
regression. Verify the known endpoint and the scoped fallback independently.

Reuse an established direct-read layout for the same OEM, model and generation
across firmware revisions. A firmware version change alone does not select another
adapter or require discovery at runtime. Verify the existing contract on the new
firmware and add a layout only when observed resources or output semantics differ.

Do not inflate expected request counts, delete path assertions, or label an
untested capability certified to make a change pass. A changed contract needs
fresh hardware evidence and an explicit explanation in the change description.

## Required completion checks

Run python3 -m pytest -q and git diff --check before declaring completion.
The CI job direct-read-contract runs the full suite, including
tests/test_direct_read_contract.py, tests/test_psu_aliases.py and
tests/test_published_redfish_archives.py. The archive check covers every certified
model/firmware, including previously validated hardware when it is revalidated.
Keep each redfish-archives/MANIFEST.json as a compact schema-2 index; put detailed evidence in
manifests/<role>/<model>.json. Update the index and recursive SHA256SUMS together.
Report actual normal request counts, real-device readback and unverified scope.
Do not call a GitHub check merge-blocking unless branch protection requires it.

For changes to management commands, shared dispatch, transports, or adapters,
follow the bilingual developer guide's pre-push validation matrix in section 7.
Reproduce reported bulk failures with the original selector and settings. Add
CLI regressions for the failing layout and partial failures. Report automated,
read-only hardware, and write or interactive hardware results separately.

## Site data

For live hardware validation, run the CLI from the checkout root using
`inventory.ini` without `-i`. Verify the selected host and role first. Reuse the
existing file. If missing, create it locally with mode `0600` from authorized
site settings. Never overwrite an existing site inventory or commit it.
Use `-i` for an explicitly selected inventory or isolated tests and report
that override. See [the developer guide](docs/DEVELOPMENT.en.md#live-inventory).

Do not commit site inventories, real credentials, tokens or raw authenticated
debug logs. Keep BCM optional; generic inventory operations must work without it.
Preserve useful operator notes such as cmsh credential lookup instructions.
Use /bin/bash for shell work. Do not issue power, firmware or other device
writes as part of read-only capability validation.

## Mandatory paired and bulk sensor acceptance

The operator requires PSU and fan reads at cluster scale. Single-node success
is never sufficient acceptance. For every supplied representative machine and
model/firmware combination, review BOTH fan and PSU capabilities together.
Record the actual endpoints, complete physical reading counts, units, zero and
alarm handling, fallback behavior and evidence for each capability.

Before declaring adaptation complete, run automated multi-node acceptance with
the requested selectors and concurrency, including --jobs 200 when requested.
Account for every selected node and every expected reading. Report failures,
timeouts, HTTP/request counts, elapsed time and process resource use. Verify
that a slow or failed node does not suppress other nodes' results, that queued
nodes receive their own execution budget, and that transports close after use.
Persist per-node results incrementally so interruptions cannot erase coverage.
Never hide failure by silently lowering concurrency or by inflating timeouts.
A supported capability with missing readings or failed bulk acceptance blocks
completion. A capability absent from hardware or BMC needs actual readback
evidence and an explicit unsupported conclusion; it is not a successful read.
No release/model-complete claim without the paired coverage and bulk evidence.

## Authoritative topology clarification

Compute-tray fan reads are mandatory on BOTH HGX and NVL. Missing compute fan
readings are a failed/incomplete adaptation, never an unsupported exception.
HGX compute trays contain physical PSUs. NVL compute trays and NVSwitch trays
do not contain physical PSUs; rack PSUs are on power shelves.
The operator explicitly permits NVL nodepsu to use HSC power as a proxy.
Label the HSC source and distinguish reported power, input/output voltage and
independently reported input/output watts. Do not invent a missing output.
Investigate NVSwitch HSC/PDB telemetry too: an empty Redfish PSU collection
does not establish the absence of HSC telemetry in BMC, NVOS or other exposed
read-only interfaces. Preserve the distinction between BMC and NVOS access.
These topology rules qualify the mandatory paired/bulk acceptance section.

## NVSwitch fan scope

Do not register NVSwitch fan commands or include fan probes in its routine
read audit. The tested N5500_LD BMC 88.0002.1962 exposes empty fan collections
and NVOS rejects the fan query. This is not a successful fan read.
Keep compute-tray fans and actual power-supply module fans on power shelves.
Reconsider another switch model only with independently verified evidence.

## CLI consistency and debugging

Device commands use PROGRAM NODE(S) [RESOURCE] [ACTION] [ARGS].
Defaults are read-only. Use node-first help and examples.
Every public command and independently parsed subcommand must support -x/--debug.
Propagate debug to actual execution and retain it across nested parsers.
Redfish debug includes reproducible curl requests and HTTP status.
Test parser placement and actual stderr. Standalone CLIs are not exempt.
Debug coverage in tests/test_help_examples.py must enumerate the complete public
parser catalog, including standalone modules, switch wrappers and gen_* scripts.
Do not replace this with a fixed list of main command roots.
Audit tools must use commands.context._apply_defaults and inventory budgets, with explicit
timeout overrides supported. BMC overrides must never become NVOS SSH credentials.
Use separate OS overrides. Debug goes to stderr, preserving JSON/JSONL/CSV data;
never log OS passwords or credential-template contents. Test actual execution
and credential routing, not only parser flag presence.

## Help examples are required completion checks

Help layout is introduction, arguments, then one Examples section at the end.
Keep examples in epilog, not description. Preserve all workflows and notes.
Normal, full and Chinese help use the same order; advanced help must not
duplicate the Examples heading. The help catalog test enforces this layout.


Follow docs/DEVELOPMENT.md section 8 and its English counterpart: every
public command, nested subcommand and new action with dedicated options must
include runnable typical examples in its own --help. Update help in the same
change as the feature; a README or separate document is not a substitute.
Cover default reads, host ranges and available preview/precheck workflows.
For writes, explain password/environment prerequisites and show application.
Run tests/test_help_examples.py: enumerate the command trees and public
auxiliary entries, require visible examples, and parse their arguments without
executing device operations. Check new action coverage, not just Examples text.

## Simple OS operations

nodeos is the unified OS SSH entrypoint; bmc is one resource group.
Keep handlers separate and reuse OS transport. BMC CRUD accepts positional
usernames/passwords. Detect slots, channels and validation resources internally.
Show short workflows in normal help and technical overrides in --help-full.
Keep nodebmc for BMC-interface operations. Test debug and help with each action.

## Keep the CLI concise

### CLI simplicity and sensor precision

Add an option only for a concrete user need. When an agreed convention supersedes old behavior, update the implementation, help, documentation and tests together and explain the impact on callers. Do not add flags, wrappers, duplicate implementations or alternate output branches solely for legacy compatibility. Keep vendor differences in adapters and use one interface for equivalent operations.

Use report.sensor_text for default sensor text, detail rows and CSV. Round decimal ties away from zero. Show whole watts, degrees Celsius, RPM and percentages. Show volts and amps with exactly one decimal place. Display missing readings as NA and retain measured zeros. Apply rounding only during rendering. Preserve collected precision in JSON, calculations, threshold comparisons and health checks. Verify shared changes against the final output of all applicable vendor and role snapshots.

Follow docs/DEVELOPMENT.md section 8 and its English counterpart for concise commands, positional inventory import, layered help and Bash completion. Do not restore inventory import -i/--apply/--from.

## Model-specific BIOS baselines and optimization

Follow the bilingual developer guide's BIOS base/opt contract. Implement each
model incrementally; use SPEC CPU submissions with recorded provenance as
references, never as GPU performance certification. Keep base and opt separate,
SMC EPB under OS control, and unsupported opt explicit. Every model acceptance
requires its own sanitized samples and replay; staging is not activation.

BIOS profile policy: one NUMA domain per CPU socket. Intel SNC must be disabled;
AMD uses NPS1 with L3 Cache as NUMA disabled, never NPS0 across sockets.
CPU virtualization must be disabled (Intel VMX / AMD SVM). CPU reference
configurations can be found on the SPEC CPU website; record actual formal
result provenance and policy overrides. Verify OS topology after activation.

BIOS profiles must use consistent OPT_INTEL / OPT_AMD target dictionaries,
with field aliases separate. Share identity, capability/registry validation,
preview, idempotence, staging and complete readback logic across OEMs.
Keep only targets, mappings, paths and justified firmware differences in OEM
adapters. Do not copy full workflows or equate shared policy with identical
hardware values. Preserve base / opt / manual --set separation and evidence gates.
Track incomplete workflow consolidation explicitly in the developer guides.

## BMC model adaptation standard

Before adding models, auditing vendors, changing shared device behavior or reviewing
firmware compatibility, follow docs/BMC-ADAPTATION-STANDARD.md (canonical v1.7)
and docs/BMC-ADAPTATION-STANDARD.en.md. Use the clause-linked
docs/NEW-MODEL-CHECKLIST.md and its English counterpart. The standard is the
normative source; this file retains project-specific execution/certification rules.

Distinguish implementation, automated tests, read-only hardware, control/interactive
hardware and physical bulk. Default hardware inspection is read-only.
Power defaults to state queries only: implement on/off and test automatically,
but actual on/off needs applicable authorization/window; state success does not
certify control. Do not repeat approval for already-authorized work.
Missing control tests remain explicit gaps, not a reason to perform unrequested writes.

Use the blank docs/templates/new-model-onboarding.md or English counterpart only
when a report is in scope; do not instantiate a device report automatically.
Keep standard IDs/version, independent result/evidence fields and restoration gaps.
Every nodevm mount/insert must complete vendor-specific vm_prepare before mount writes.

Vendor-first migration follows docs/BMC-ADAPTATION-PLAN.md and its English version.
Organize NVL as vendor/nvl/gb200|gb300/compute_tray|nvswitch_tray|powershelf;
record every role slot without inventing support or assembly supplier bindings.
Reuse archived samples first and retain existing role coverage. The agreed standard takes priority over historical compatibility; migrate conflicting interfaces explicitly without adding compatibility scaffolding.

## Architecture, evidence and documentation maintenance

Use the normative [standard v1.7](docs/BMC-ADAPTATION-STANDARD.md), especially
CAP-CONSOLE, ARCH-01, LAYER-01, DATA-01 and INVENTORY-01. The [developer guide](docs/DEVELOPMENT.md)
explains extension methods; the [checklist](docs/NEW-MODEL-CHECKLIST.md) maps work.
Do not duplicate standard clauses here. Preserve project execution requirements above.

Keep `vendors/<vendor>/generic|hgx|nvl` and the agreed NVL model/three-role hierarchy.
Use `generic/`, `hgx/` and `nvl/` packages with `__init__.py` entrypoints for the platforms each vendor supports; keep functional modules inside those packages.
Complete powershelf adapters are independent per vendor/model; common layers contain
interfaces and vendor-neutral workflows. Do not restore removed compatibility trees,
fabricate module identities or infer component suppliers from compute vendors.
Do not independently change agreed category names, hierarchy or support boundaries.
Such changes require the user's explicit agreement; already-authorized work does not.

Before migration, review the [GB300 validation history](docs/NVL-VALIDATION.md)
and fixed JSON baseline. SMC, Wistron and Lenovo GB300 validation must be preserved.
The original migration baseline recorded unavailable environments; reuse its
saved evidence without requiring repeated validation. Later SMC/Wistron site
checks are recorded separately in the hardware validation guides. Do not infer
current availability or erase later evidence from the historical baseline.
Retain earlier validation within its recorded scope and recover missing association details from source evidence.

Use docs/hardware/<vendor>/<generic|hgx|nvl>/<model>/ with NVL roles retained.
The root hardware/MANIFEST.json is schema 3; each redfish-archives index is schema 2.
Preserve source identities, original payloads, hashes, strict replays and open gaps.
Only inventory.example.ini is the public inventory example. Sensor and role-status
node* commands target compute, nvsw* NVL NVSwitch and ps* NVL powershelves.
Common management queries retain their own target scope; nodefru also reads
explicitly selected powershelf chassis, as documented in COMMANDS.

Documentation entry point: [docs/README.md](docs/README.md).
Update affected bilingual guides, standard/checklist/template references, inventory
and evidence links with the implementation change. Keep both root READMEs focused
on project purpose, installation/minimal configuration, common queries and document
links. Update them when those introductory workflows change; maintain command
details, adapter behavior, model coverage and validation history in their topic guides. Keep methods, normative
requirements, current work and historical observations separate. Preserve useful
operator instructions and historical evidence when reorganizing. Check links,
versions and obsolete paths; document actual validation and remaining gaps.

Use stable product models for names/directories, with raw BMC identity and BIOS/BMC versions in separate metadata. Follow MODEL-01; audit all vendors rather than special-casing one example. Never broaden evidence by normalizing a directory name.

For MAC work, use the developer guide section "MAC snapshot collection and acceptance" and CAP-MAC. Review the model-specific port map and unresolved response dependencies before marking the MAC scope complete.

## Capability-scoped evidence collection

Follow the scoped-evidence sections in both developer guides. Check existing
evidence first. A live retest of current code reuses matching archives and
completed offline verification; collect only confirmed gaps affecting the task.
Do not broaden a retest into fresh archival, certification or export development.
Before collecting,
map requested capabilities to required resources/fields and verification methods.
Complete means complete for that scope, not the entire Redfish tree. Reuse
matching evidence; do not crawl unrelated resources, expand budgets repeatedly,
or archive unused payloads. Cover relevant URI/query/page/registry dependencies.
Fix exporter omissions with regressions. Bound retries and document genuine
device limitations, exclusions and affected conclusions. Explicitly gapped
evidence may be delivered; never claim complete coverage or acceptance of the
affected capability. Publish reusable sanitized evidence, manifests, checksums
and replays with the corresponding change; keep raw provenance restricted.

## BIOS optimization candidates are independent

Follow the developer guides' per-setting BIOS policy. Adopt individually
supported SPEC candidates and report exclusions. Optional missing, read-only,
ambiguous or unmapped settings must not block other supported candidates.
Required topology/virtualization policy still blocks writes when unmet.
Missing firmware option descriptions require investigating matching evidence
and established OEM mappings, not abandoning adaptation or guessing values.
Do not independently downgrade the user's request to an unsupported notice.

## Read evidence maintenance

Keep one current Redfish snapshot per vendor, role, model, firmware and layout.
Retain distinct exceptional states and track replaced payloads through Git
and previous_capture metadata. Store site validation summaries in the existing
bilingual hardware validation guides. Do not create dated audit directories
or separate batch history files. Follow the developer guide and run both
tests/test_read_audit_replay.py and tests/test_published_redfish_archives.py
for shared reads. Derive applicability from roles, independent of OEM registration.


## Confirmed legacy migration

For an operator-confirmed, hardware-validated legacy baseline, complete source/action
comparison and offline migration regression without requiring repeated device reproduction.
Preserve the prior validation within its scope. Record current device tests separately.
This workflow completes migration; it does not certify a new model, firmware or control.
See both developer guides and docs/OEM-CROSSWALK.md#hgx-current.

## Virtual media network troubleshooting

Before investigating nodevm Connection Failure, InvalidIndex or retained image URLs,
read docs/VIRTUAL-MEDIA-NETWORK.md and its English counterpart, plus the model record.
Distinguish CLI-host URL access, actual BMC fetching and host visibility. Correlate NAT
sources and server reply routing before retrying media operations. Diagnose is read-only;
printed route advice is not executed. Preserve the incident evidence and avoid repeating
already documented ineffective clearing attempts or inferring success from HTTP 202.

## Concrete model module consistency

For every new or moved concrete model, follow ARCH-01 and audit all registered
siblings in that vendor/platform before editing. Use an independent model module;
shared models/common/base and platform entrypoints retain shared/default logic.
Migrate registration, active evidence class identifiers, tests and docs together.
Run tests/test_model_module_layout.py and tests/test_vendor_layout.py, then the
full suite. Never expand the historical shared-layout baseline to admit new models,
leave partially split siblings, add re-export shims or fake class module identities.
CI detects inconsistencies; fix them before pushing. It does not auto-edit code or
grant device-write permission.

## Task selection

Use [the procedure](docs/templates/procedure.md) or [English](docs/templates/procedure.en.md). Select by intent. Keep existing authorization and scope. Record results in the response unless a report is requested.

- 认证新机型 / Qualify a new model → [template](docs/templates/new-model-onboarding.md)
- 补齐已有机型 / Extend an existing model → [template](docs/templates/existing-model-extension.md)
- 复验机型 / Revalidate a model → [template](docs/templates/model-revalidation.md)
- 检查固件兼容性 / Check firmware compatibility → [template](docs/templates/firmware-compatibility.md)
- 新增命令或能力 / Add a command or capability → [template](docs/templates/capability-extension.md)
- 离线回归 / Run offline regression → [template](docs/templates/offline-regression.md)

## Stable architecture

Keep the current package boundaries, inventory fields, command defaults and output contracts stable. Extend existing modules for confirmed defects, new models, capabilities, safety, performance and reliability. Obtain maintainer approval for structural changes across layers or incompatible interfaces. Style preferences and tool changes alone do not justify reorganization.

### Compatibility checks

Run tests/test_architecture_contract.py in a Git checkout. Keep the ae00fcb
baseline independent of the code under test. Changing the rules or baseline
requires maintainer approval. Document the reason, affected users, migration
and regression results. Never refresh expectations solely to clear a failure.
Follow the regression procedure in docs/DEVELOPMENT.md.
