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

Read the relevant OEM adapter and both:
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
Keep MANIFEST.json as a compact schema-2 index; put detailed evidence in
manifests/<oem>/<role>/<model>.json. Update the index and recursive SHA256SUMS together.
Report actual normal request counts, real-device readback and unverified scope.
Do not call a GitHub check merge-blocking unless branch protection requires it.

For changes to management commands, shared dispatch, transports, or adapters,
follow the bilingual developer guide's pre-push validation matrix in section 7.
Reproduce reported bulk failures with the original selector and settings. Add
CLI regressions for the failing layout and partial failures. Report automated,
read-only hardware, and write or interactive hardware results separately.

## Site data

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
Defaults are read-only. Prefer node-first help/examples and preserve legacy syntax.
Every public command and independently parsed subcommand must support -x/--debug.
Propagate debug to actual execution and retain it across nested parsers.
Redfish debug includes reproducible curl requests and HTTP status.
Test parser placement and actual stderr. Standalone CLIs are not exempt.
Debug coverage in tests/test_help_examples.py must enumerate the complete public
parser catalog, including standalone modules, switch wrappers and gen_* scripts.
Do not replace this with a fixed list of main command roots.
Audit tools must use cli._apply_defaults and inventory budgets, with explicit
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
firmware compatibility, follow docs/BMC-ADAPTATION-STANDARD.md (canonical v1.3)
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

## Agreed vendor layout and change governance

Future additions, remediation and refactoring must use `vendors/<vendor>/generic|hgx|nvl`:
- `generic` contains ordinary server models; `hgx` contains confirmed HGX products, not every GPU server.
- `nvl` uses concrete models such as `gb200` and `gb300`, each accounting for `compute_tray`, `nvswitch_tray` and `powershelf`. Create executable entries only for implemented roles; record gaps without empty implementations or invented support.
- Each concrete model has an independent registration and implementation entrypoint. CPU, memory and card differences do not split models. Share protocols/workflows without concrete-model inheritance.
- Delta, Flex, LiteOn and Megmeet are powershelf component suppliers within existing scope. Share component protocols, but keep product-owned powershelf entrypoints under each system vendor NVL model. Register generations/models only from confirmed information, not all as GB300.
- An NVL system vendor may reference an evidenced component implementation through its powershelf entrypoint. Record product ownership, actual component supplier and BMC stack separately. Do not infer switch/power suppliers from compute vendors or invent assembly bindings. Shared workflows may remain generation-neutral without certifying a particular model.
- Remove old top-level `oem/generic`, `oem/hgx` and `oem/nvl` trees, updating internal imports, tests and active evidence indexes. Keep no directory shells, virtual namespaces or fabricated class module identities. The new standard takes priority. Keep existing usage only where it adds no burden; migrate conflicting interfaces and tests explicitly rather than adding compatibility scaffolding.
- Map active evidence class identifiers one-to-one without expanding certification or legacy exceptions. Preserve raw archives and evidence scope.
- Do not independently rename categories to `server`/`gpu` or change agreed categories, names, hierarchy or support boundaries. Explain reasons, impact and migration, discuss with the user and obtain explicit agreement before such changes. Already-authorized work within these agreements needs no repeated approval.

Directories express code organization, not actual resources, product ownership or capability evidence. Unimplemented categories need no empty directories.

Directory cleanup is complete as recorded in the migration plan. Enforce the agreed layout in future changes; existing functional/evidence gaps remain separate.

## Preserve validated GB300 product roles


### Previously validated GB300 products and role baseline

SMC, Wistron and Lenovo are the previously validated GB300 system vendors;
other system vendors have not been validated by the operator.
Keep compute_tray, nvswitch_tray and powershelf under each vendor's
`vendors/<vendor>/nvl/gb300/`. Component suppliers are not separate system products.
Delta, LiteOn, Flex and Megmeet supply components; share protocols internally,
while product entrypoints, role ownership and validation history stay under the GB model.

The [fixed migration baseline](NVL-VALIDATED-BASELINE.json) preserves existing role validation.
Historical development notes, inventory examples and commits establish Wistron with
Delta NVIDIA_PMC 3.1.6 and NVIDIA N5500_LD 88.0002.1961.
Continue recovering SMC/Lenovo association details. Missing historical detail is
not unverified hardware; retain previous conclusions without inventing bindings.
This baseline is not whole-model capability certification and expands no
model/firmware/action/backend evidence.

`product_vendor` records the system product owner; `oem` remains the managed
component's actual supplier. A Wistron GB300 shelf uses product_vendor=wistron,
oem=delta; its switch uses product_vendor=wistron, oem=nvidia.
Resolve product roles using actual component identity, never compute-vendor guesses.
Selectable code variants do not assert that every supplier was tested in that product.

The three original hardware environments are unavailable. Reuse saved snapshots,
NVOS and control records offline to regress exact requests, complete readings,
actions and restoration. Do not require repeated hardware validation for migration.
New or previously uncovered functionality has independent status without negating
past validation. Audit original records, product roles, actual implementations and
regressions together; class/test counts alone are insufficient.
