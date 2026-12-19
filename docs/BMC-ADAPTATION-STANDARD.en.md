# BMC model onboarding and adaptation standard

Version: 1.7. Effective: 2026-12-18.
[Canonical Chinese standard](BMC-ADAPTATION-STANDARD.md).
Maintain normative requirements in the canonical standard; this translation must
have the same version, clause IDs and meaning. Implementation guidance:
[DEVELOPMENT.en.md](DEVELOPMENT.en.md). Execution:
[checklist](NEW-MODEL-CHECKLIST.en.md) and [blank template](templates/new-model-onboarding.en.md).

Applies to new models, existing vendor/model cleanup, shared optimizations and
firmware compatibility reviews. Apply each clause by scope, implementation,
default inspection, further validation, success criteria and failure handling.
This standard grants no device write, reset, reboot, power-off or file-transfer
authorization. Existing task authorization retains its scope.

## 1. Model identity and code organization

<a id="MODEL-01"></a>

### MODEL-01: Model and validation scope

Identify a model by the vendor's concrete product model. CPU, memory, NIC and
storage differences are configurations, not new models. Different firmware
normally uses the same adapter; add compatibility branches for observed interface
or semantic changes. Record OEM, reported model/aliases, platform, generation,
role, BMC/BIOS firmware and management layout. Identify compute/switch trays,
power shelves, host/subordinate controllers and resource instances separately.

Product names, directories and adapter identities use stable vendor product models. BIOS/BMC versions, configuration suffixes, CPU/memory/card choices and raw BMC-reported model strings belong to separate metadata/evidence fields. Multiple firmware samples stay under one product model; a version change alone must not create a new model/class/directory. Normalize aliases only from confirmed information, preserving original reported strings and exact evidence scope. Do not mechanically strip suffixes that distinguish real products. Example: KR9288-X3 is the product directory; KR9288-X3-A0-F0-01 remains the reported identity in evidence. HPE Gen10 Plus/Gen11 and distinct SMC NBRT/NB3RT products remain distinct.

<a id="ARCH-01"></a>

### ARCH-01: Shared mechanisms and model entrypoints

The framework owns commands, transports, credentials, output, errors, budgets and
bulk execution. Vendor/BMC implementations share protocols and workflows.
Register each model independently with an entrypoint declaring matching,
capabilities, default resources and differences. Thin classes or declarative
configuration may carry model information; an empty class cannot replace scope
and capability declarations. Concrete models must not inherit another concrete
model's capabilities. Fix shared behavior once and regress affected models,
rather than copying complete workflows.

Use an independent module or the established model directory for a concrete model.
Shared models.py/common.py/base.py and platform entrypoints contain shared mechanisms
and vendor defaults. Do not add a new concrete model to those shared files.
When splitting a vendor/platform, review and migrate all its registered concrete models
together; do not leave a mixed shared/model layout. Confirmed aliases of one real
product may share an implementation. Re-exports, fabricated __module__ values or
empty shells do not constitute migration. Update registrations, active certification
class paths, tests and documentation one-to-one; preserve raw evidence and scope.
Untouched historical layouts remain bounded by the existing registry baseline;
do not expand them into exceptions for new models.
tests/test_model_module_layout.py checks Generic/HGX product registrations;
the existing NVL model/role checks remain in force. Resolve failures before committing;
the check does not rewrite device control workflows automatically.

Future additions, remediation and refactoring must use `vendors/<vendor>/generic|hgx|nvl`:
- `generic` contains ordinary server models; `hgx` contains confirmed HGX products, not every GPU server.
- `nvl` uses concrete models such as `gb200` and `gb300`, each accounting for `compute_tray`, `nvswitch_tray` and `powershelf`. Create executable entries only for implemented roles; record gaps without empty implementations or invented support.
- Each concrete model has an independent registration and implementation entrypoint. CPU, memory and card differences do not split models. Share protocols/workflows without concrete-model inheritance.
- Delta, Flex, LiteOn and Megmeet are powershelf component suppliers within existing scope. Each system vendor/model owns its full powershelf implementation; do not place complete component adapters in the shared protocol layer. Register generations/models only from confirmed information, not all as GB300.
- An NVL system vendor maintains its own complete powershelf implementation with matching component evidence. Record product ownership, actual component supplier and BMC stack separately. Do not infer switch/power suppliers from compute vendors or invent assembly bindings. Shared workflows may remain generation-neutral without certifying a particular model.
- Remove old top-level `oem/generic`, `oem/hgx` and `oem/nvl` trees, updating internal imports, tests and active evidence indexes. Keep no directory shells, virtual namespaces or fabricated class module identities. The new standard takes priority. Keep existing usage only where it adds no burden; migrate conflicting interfaces and tests explicitly rather than adding compatibility scaffolding.
- Map active evidence class identifiers one-to-one without expanding certification or legacy exceptions. Preserve raw archives and evidence scope.
- Do not independently rename categories to `server`/`gpu` or change agreed categories, names, hierarchy or support boundaries. Explain reasons, impact and migration, discuss with the user and obtain explicit agreement before such changes. Already-authorized work within these agreements needs no repeated approval.

Directories express code organization, not actual resources, product ownership or capability evidence. Unimplemented categories need no empty directories.

<a id="ROUTE-01"></a>

### ROUTE-01: Identity, routing and fallback

Reads and writes for a model use the same model entrypoint; writes must not fall
back to a different generic vendor implementation. Normalize OEM rebadges and
model aliases without broad matching. Discovery of an unknown model is not
certification. Honor explicit system_id, manager_id, chassis_id and slots.
Confirm actual write targets; configuration/cache conflicts stop writes.
Use verified direct layouts first and capability-scoped discovery after failure.
Authentication/permission failures must not silently change targets/backends.
Declare transport and firmware branch rules and preserve CLI compatibility.

## 2. Capability catalog and gates

<a id="CATALOG-01"></a>

### CATALOG-01: Implementation gates and inspection scope

| Capability | Implementation level | Default hardware inspection | Further validation |
| --- | --- | --- | --- |
| MAC | Required | Physical host NIC/port addresses and mapping | Independent complete-port acceptance |
| Fan | Required | Complete readings, units, health, readable control settings | Authorized max/auto/readback/restoration |
| PSU | Required where physically applicable | All real modules: presence/health/supply/redundancy and available readings | Fault scenarios independently when available |
| Power | Required | Power-state query only | Actual on/off needs applicable authorization and a window |
| nodeconsole | Required for compute | Check advertised IPMI SOL and BMC SSH serial prerequisites | Authorized serial entry, host output, detach and cleanup |
| BIOS | Expected baseline | Current/pending/registry, supported attributes, truly read-only preview | Authorized setting/staging/activation/restoration |
| Eventlog | Expected baseline | Complete logs, sources, pages and empty logs | Clear is a separate control capability |
| Bootorder | Prioritized enhancement | Available persistent/pending order and one-time override | Implement modification where possible; authorized readback/activation/restoration |
| RemoteMedia | Prioritized enhancement | Service/slot/action queries only | Authorized prepare/mount/confirm/eject/cleanup per protocol |

A missing required implementation leaves baseline functionality incomplete.
Missing expected-baseline functionality is an explicit baseline gap, not a claim
of complete baseline functionality. Missing enhancements alone do not block a
baseline-functionality conclusion. Evidence-based unsupported/not-applicable
cases are role-scoped exceptions, not passes. Report implementation completeness,
automated tests, read-only hardware, control hardware and physical bulk separately.
A read-only conclusion is allowed without control hardware testing, but must not
claim control or whole-model certification.

Also catalog existing temperature/inlet/power/monitoring, Inventory/FRU, firmware
reads/upgrades, one-time/network boot, clear-log, BMC accounts, tasks
and OS operations. This standard does not silently promote these ungraded
capabilities to new hard gates; they must still be accounted for.

<a id="CAP-MAC"></a>

### CAP-MAC: Physical addresses

`nodemacs` enumerates NIC and port MAC addresses completely while retaining each address-to-interface association. For a new model, inspect the NIC, port and management resources actually exposed by the device. Implement paths, field interpretation and output formatting in that vendor's OEM adapter. Common code handles dispatch, transport and result delivery; formats may differ by vendor.

Include at least the MAC and its NIC or port identifier. Include reported model, slot and PCI/BDF information when available; retain link state and speed as supporting information. Distinguish physical host, BMC management, virtual and boot-entry sources. Represent missing fields honestly without inventing values. Preserve other network types' address semantics.

Emit NICs, ports and addresses in device-returned order and read every page. Preserve reported values and records without sorting, deduplication, Up/Down filtering or removal of ports with zero, null or placeholder addresses. A migration retains the legacy fields, records and default query scope; host and BMC information previously returned together remains available in one default invocation. PXE address eligibility belongs to boot selection, not inventory-output filtering.

Acceptance compares each actual NIC and port, source resource, MAC mapping, field value and output order through the real Runner/CLI against matching raw responses or validated legacy output. Regressions cover Down ports, zero values, null fields, multiple addresses, virtual or management interfaces and pagination. Nonempty output, row counts and passing-test totals do not replace item-by-item completeness checks. Record evidence, expected and observed ports, missing resources and unverified scope. Reuse existing snapshots and collect only confirmed gaps affecting this verification.


For each new model, use the developer guide MAC snapshot checklist for adapter/port/function bodies, PCI associations, full boot options and management members. Submit per-port evidence mapping. Unchecked BF3 count, port identity or MAC/PCI association is an explicit gap and prevents a complete MAC-scope claim.

<a id="CAP-FAN"></a>

### CAP-FAN: Readings and controls

Choose the `nodefan` display unit during model onboarding. RPM is the default. Declare `fan_display_unit = "%"` only for models verified to expose only PWM or percentage. Missing RPM stays NA or an explicit error even when PWM is present. Never convert PWM or percentages to RPM. `nodefan NODE --details` lists all channels including PWM as ID, name, value, unit and health. Keep zero and missing RPM readings distinct. Health checks, summaries and JSON retain all channels.

Read every real fan with explicit PWM-percent/RPM units. Implement at least auto
and max. Explain whether max means a cooling profile, minimum-speed limit or fixed
full speed. Authorized tests compare the same fans, stability, health and restored
state; auto is not necessarily the original configuration.
Compute-tray fan reads are mandatory on HGX and NVL; missing adaptation is not
not-applicable. Do not register NVSwitch fan commands or routine probes. Retain
AGENTS.md scope restrictions; reconsider another switch model only with independent
evidence and an explicit scope change.

<a id="CAP-PSU"></a>

### CAP-PSU: Physical modules and HSC

Review fan and PSU/HSC together. HGX compute trays contain physical PSUs.
NVL compute trays and NVSwitch trays do not; rack PSUs are on power shelves.
NVL nodepsu may report HSC power proxies with explicit source/scope. Distinguish
health from power, input from output watts and voltage; HSC readings do not
certify physical PSU health. Investigate switch HSC/PDB telemetry too; an empty
PSU collection does not establish absent telemetry. Missing redundancy, power
or health fields remain unknown/unavailable, never inferred healthy.

<a id="CAP-POWER"></a>

### CAP-POWER: Power control

Implement state, on and off; declare graceful and forced shutdown separately,
without substituting forced power-off for every shutdown. Reset/cycle are
independent capabilities. Default onboarding checks query state only and never
power-cycle a host for acceptance. With state-only evidence record: hardware
state query verified; control implementation/automated results; control hardware
unverified. Reuse control evidence within matching model/firmware/layout scope;
do not repeat physical on/off on every machine.

<a id="CAP-BIOS"></a>

### CAP-BIOS: Settings, optimization and activation

Declare writable attributes, values, dependencies, settings objects,
current/pending state and activation. Not every BIOS property must be writable.
Share validation, preview, idempotence, staging and complete readback.
Separate base/opt/manual. Retain OPT_INTEL/OPT_AMD and project policy: one NUMA
domain per socket; Intel SNC disabled; AMD NPS1 and L3 Cache as NUMA disabled;
CPU virtualization disabled. Retain vendor policies such as OS-controlled SMC EPB.
Formal SPEC CPU references need URL, result ID, date, workload, configuration
differences and policy overrides. No universal-optimality or GPU-certification
claim without target-workload evidence. After authorized activation verify OS
NUMA/virtualization; staging is not activation.

<a id="CAP-CONSOLE"></a>

### CAP-CONSOLE: Compute serial console

Every compute model must implement nodeconsole. Require at least one authorized
end-to-end serial session per representative model and firmware. Record each
backend separately. Verify the target, authenticate, enter the serial channel,
observe host output, detach locally and verify cleanup. A protocol flag, SSH
login or BMC prompt alone cannot pass. Record unavailable prerequisites and
untested backends. Leave model acceptance open without a successful session.
Protect existing sessions and credentials. Do not log keystrokes. Configuration
changes, forced disconnection and resets require separate authorization.

<a id="CAP-LOG"></a>

### CAP-LOG: Event logs

Identify host/subordinate controller sources. Paginate completely and preserve
available device timestamps, timezone and severity; explain absent fields and
retain diagnostic identifiers. Valid empty logs may pass read acceptance.
Query success neither certifies nor authorizes clear-log actions.

<a id="CAP-BOOT"></a>

### CAP-BOOT: Boot order

Distinguish UEFI/Legacy, current/pending persistent order, one-time overrides and
actual boot results. Map disks, NICs/ports/MACs and virtual media; check duplicates,
completeness and pages. Modification needs preview, supported-value checks,
preservation of unselected entries, idempotence and full readback. Verify actual
activation/restoration after an authorized reboot. Routine inspection cannot
change the live boot path.

<a id="CAP-VM"></a>

### CAP-VM: Remote media

Declare protocols, slots and media types separately. Check readiness before mount.
Service enablement belongs to mount preparation; status/eject do not enable it.
Skip redundant enable writes; enable a disabled service through its supported
vendor interface and confirm activation. Unknown, failed or pending-reset states
block insertion, including later attempts where a configured flag reads enabled.
Adapters without a separate switch check their actual service/slot readiness;
never guess another vendor's enable API. Protect existing media and validate
image identity and credential routing. Distinguish configured URLs, BMC image
fetch and host visibility. Authorized hardware tests cover mount/readback/eject/
readback and cleanup. Mount authorization does not imply BMC-reset authorization.

## 3. Shared execution requirements

<a id="READ-01"></a>

### READ-01: Completeness and precise reads

Validate identity, expected objects, readings, units, zero/null/Absent/nonfinite
values, alarms, duplicates and pagination. Unknown is not healthy. Enumerate
configuration differences; fixed counts need layout evidence and must not be
copied blindly from another configuration. Exercise exact normal path/order/count,
default arguments, explicit IDs, failures and scoped fallback through production
Runner/CLI, not parsing alone.

<a id="WRITE-01"></a>

### WRITE-01: Authorization and default read-only inspection

Required implementation does not require routine execution of controls.
Default hardware inspection is read-only; previews/prechecks must really avoid
writes. Execute under existing task authorization; separately establish scope for
unauthorized writes/resets/reboots/power-offs/upgrades. Do not request approval
again for already-authorized work. Checklists/examples grant no authorization.
Normal operations achieve the requested target; validation restores the agreed
state and does not automatically undo user-requested changes.

<a id="WRITE-02"></a>

### WRITE-02: Write lifecycle, conflicts and restoration

Use prerequisites/identity/permission/license/occupancy checks, baseline,
validation/preview, execution, task/state waiting, fresh readback, activation
assessment and agreed restoration/cleanup.
Avoid redundant writes; handle same-device conflicts and applicable ETag/version
conditions without silently overwriting others. Report partial success/current
state. Restoration must be safe and authorized; report restoration failure and
never substitute defaults for the original configuration.

<a id="WRITE-03"></a>

### WRITE-03: Asynchrony, lost responses and activation

HTTP 2xx/202, configured flags and matching staged values do not alone prove
completion. Check terminal task results and distinguish ready, task pending,
BMC reset pending and host reboot pending. Write readback must not use stale
cache. After lost responses inspect tasks/state before considering another write.
Bounded retries, waits and fallback share the node deadline. Stop uncertain
operations and report recovery options.

<a id="TEST-01"></a>

### TEST-01 Proactive pre-delivery regression checks

When adding, changing or reviewing a capability, check affected commands and shared paths. Record expected and observed results for successful and failing cases for each applicable action. Include a reproducer in the automated tests when fixing a confirmed defect.

1. **Write boundary.** Keep the real CLI, vendor handler and HTTP client in offline tests. Simulate responses at the network send boundary. Assert each method, target, payload and request count. Failed preflight and read-only previews must produce zero writes. For writes including POST and PATCH, fail on 301, 302, 303, 307 and 308. Never follow automatically, report success after a redirected GET or resend to another target. Submit one-shot operations such as `reseat` only once. For allowed conflict retries, check fresh reads, preconditions and retry limits.
2. **Output and exit status.** Cover success, 401/403, 404, 5xx, error bodies on 2xx, timeouts and disconnects. For example, a denied, failed or indeterminate SEL clear must identify the node and cause and exit nonzero. Preserve successful results in mixed batches and reflect any failure in the process status. Never suppress exceptions or infer success from empty output.
3. **Acceptance and activation.** A 202 only confirms acceptance. Submission-only commands may succeed on acceptance if they explicitly state that completion is unverified. Commands promising activation must verify final task and target state. Exercise lost responses, failed tasks, stale cache and readback mismatches under WRITE-03.
4. **Configuration and coverage.** Run the real parser and offline routing checks on the root example, generated examples and copyable documentation snippets. Supply only necessary placeholder hosts and credentials. Verify vendor, family, omitted and custom GPU labels, roles and selected implementations. Separate missing implementations, offline checks, live reads, live controls and batch evidence by action, backend and firmware. Test counts cannot certify a model.
5. **Cleanup review.** Check affected paths for unused parameters, retired entry points, duplicate dispatch and stale documentation. Follow LAYER-01 to preserve independently maintained vendor and model behavior. Record gaps and reasons. Never mark known failures as passing. Support defect reports with a reproducer or specific code evidence. Mark insufficient evidence as unverified, not as a confirmed defect. Offline checks do not authorize live writes.

<a id="TRANSPORT-01"></a>

### TRANSPORT-01: Backends, credentials and failure classification

Record Redfish, IPMI, BMC SSH, OS SSH/NVOS and image-service evidence separately.
Route credentials correctly, minimize exposure, release connections and redact
logs/debug/errors/samples. Distinguish hardware limitations, permission/license/
configuration prerequisites, implementation gaps, transport failure and device
faults. Missing prerequisites remain unverified with reasons, not unsupported.
Preserve explicitly selected backends/resources.

<a id="BULK-01"></a>

### BULK-01: Scale, isolation and resources

Run nodes at requested concurrency; queued nodes get individual execution
budgets. Per-node waits/retries share the total budget. Slow/failed nodes must not
suppress others. Cover rate limits, cancellation/interruption, connection cleanup
and incremental results. Reproduce selectors and requested concurrency for paired
fan/PSU; never silently reduce jobs=200 when requested. Account for every node,
reading, failure/timeout, request, elapsed time and process resource use.
Separate simulated bulk, single hardware and physical bulk. Do not inflate
timeouts to hide regressions.

<a id="CLI-01"></a>

### CLI-01: Interfaces and diagnostics

Preserve node-first syntax, read-only defaults, exit status and compatibility.
Each public command/subcommand needs runnable help examples and actual debug
coverage. Debug goes to stderr, preserves structured output and does not expose
secrets in reproducible diagnostics. Follow developer help-layout, Chinese-help
and Bash-completion rules.

## 4. Acceptance, evidence and maintenance

<a id="EVIDENCE-01"></a>

### EVIDENCE-01: Independent states and evidence

Record implementation, automated regression and hardware read/control/interactive/
physical-bulk states separately.
Implementation: absent, partial, implemented. Automated regression: not run, passed, failed. Hardware states are verified, failed, unverified,
unsupported and not applicable. Blank means unverified. Keep failures; unsupported/
not-applicable conclusions need model/topology evidence.
Scope evidence by OEM/model/role/firmware/layout/action/backend/protocol; never
inherit certification. Publish sanitized samples, schema-2 model manifests/index,
checksums, strict replays and corresponding support/certification records.
Restricted records retain source, capture time, raw evidence and code revision;
never commit site secrets. Missing samples/readback/required paired or bulk
coverage blocks corresponding capability or whole-model certification claims.

Reuse saved samples for offline reproduction, adaptation and regression.
Start remediation with matching archives through actual Runner/CLI strict requests
and complete results; capture only missing scope rather than retesting every device.
Prose is not response evidence; read snapshots do not prove physical writes, while
write records can replay protocol handling. Older samples regress compatibility
without extending certification. Report samples, capabilities, results and gaps.

<a id="MAINT-01"></a>

### MAINT-01: Firmware, regressions and compatibility

Reuse established layouts across firmware; extend only for observed changes
rather than copying implementations by version. Revalidate affected capabilities.
Shared framework/vendor changes regress multiple affected models. Preserve CLI,
output and default-path compatibility; explain regressions, deprecations and
migration effects. Legacy unreviewed code gains no certification and the
legacy_unreviewed exception must not grow to make tests pass.

<a id="GOVERN-01"></a>

### GOVERN-01: Versioning, traceability and gradual remediation

Maintain the canonical standard/translation, developer links, checklist and
template using the same clause IDs. Update version/changelog for semantic or gate
changes. Exceptions need scope, reason, evidence and follow-up.
Gradually automate executable contracts; document checks do not certify code or
hardware. Audit/remediate existing models clause by clause, separating structural
compliance, baseline capabilities, enhancements and evidence scope.
Adopting this standard does not relabel historical acceptance, enable capabilities
or execute device operations. Run full pytest and git diff --check before completion;
commit/push within task scope.


<a id="LAYER-01"></a>

### LAYER-01: Common interfaces and vendor implementations

Check existing extension points first. Keep behavior specific to one model in its implementation.
Share behavior across models of one vendor within that vendor's OEM adapter.
Leave shared code unchanged when the model or vendor adapter can handle the change.
If an extension is necessary, document the gap and add only the smallest general mechanism needed.
Check requests and failure paths for affected models and vendors even when interface signatures stay the same.

caps, subjects and transport own common interfaces, workflows, validation, output
and transport primitives. Do not branch on BMC vendor names for proprietary paths,
layouts or write semantics. Vendor adapters implement the common interfaces.
Oem declares firmware paging, boot preplanning, fixed-order reads and planning;
the common Plan defines read, request, display and comparison contracts, implemented
by vendor plans such as SMC/Aivres. HPE accounts and Dell racadm belong to their
vendor trees. NVIDIA owns NVOS telemetry behind the registered capability backend.
Keep identity recognition and generic hardware-label parsing distinct from implementation.

Each vendor/model independently owns its complete powershelf implementation,
paths, layouts and controls under vendors/<vendor>/nvl/<model>/powershelf.
Allow limited duplication instead of cross-vendor adapter sharing, selectors,
inheritance or re-exports. Share only generic transport, authentication, budgets,
pagination and similar primitives. Available supplier variants do not expand
historical hardware certification; retain the three validated GB300 baselines.

<a id="DATA-01"></a>

### DATA-01: Vendor/model evidence organization

Unify material under docs/hardware/<vendor>/<generic|hgx|nvl>/<model>/.
Keep BIOS profiles and Redfish captures together in bios-profiles and
redfish-archives, retaining NVL component roles. Record reported source/component
vendor separately from confirmed product ownership. Do not invent associations;
unassigned source captures retain their source-vendor identity and explicit scope.
The root MANIFEST.json schema 3 locates evidence. Each Redfish directory retains
schema 2 model indexes/details and SHA256SUMS relative to that directory.
The root index preserves original payload SHA256 values. Compare files across
migration and run every original strict replay without erasing partial captures or gaps.

<a id="INVENTORY-01"></a>

### INVENTORY-01: One inventory example and stable roles

Maintain only inventory.example.ini at the repository root, grouped by vendor
and representative model. Include `oem`, `platform`, optional `gpu`, NVL `role`, addresses,
resource selection and independent BMC/NVOS credentials, documentation addresses,
credential placeholders and minimal read examples. Unknown component identities
remain explicit placeholders, never guessed. node* manages compute, nvsw* only
NVL NVSwitch, and ps* only NVL powershelves. Preserve role filtering through
reorganization and exercise the real inventory parser and routing.
Update READMEs, bilingual guides, standard, checklists, templates and evidence
links together, removing obsolete paths and contradictory instructions.

Sensor and role-status prefixes retain these role filters. Common management queries keep their documented scope; for example, nodefru can read an explicitly selected powershelf chassis. This does not authorize controls or extend another command’s target roles.

## Changelog

- 1.7: Require independent product modules, consistent sibling migrations, one-to-one registry/evidence paths and automatic layout checks.

- 1.6 Added TEST-01 for write failures, CLI status, examples and coverage review.
- 1.5: Require compute serial console acceptance under CAP-CONSOLE.
- 1.4: Independent powershelf implementations, vendor-free common interfaces, unified hardware evidence and one inventory example.

- 1.3: Restore product-owned GB300 component roles and freeze previously validated SMC/Wistron/Lenovo scope; archive-first migration without repeating unavailable hardware tests.

- 1.2: Fix generic/hgx/nvl names, clarify powershelf suppliers, remove legacy top-level aliases and require agreement for architectural changes.

- 1.1: Vendor-first organization, NVL GB200/GB300 role hierarchy, compatibility and coverage gates.

- 1.0.1: Clarify archive-first remediation/replay and gap-only capture without expanding certification.

- 1.0: Model/shared implementation rules, capability levels, default read-only
  inspection, control authorization, power-state-only default validation,
  evidence layers, topology exceptions, bulk and maintenance requirements.


### Previously validated GB300 products and role baseline

[NVL validation history / 历史验证范围](NVL-VALIDATION.en.md) · [Machine-readable baseline / 固定基线](NVL-VALIDATED-BASELINE.json).

### ARCH-01 maintenance

Keep the current package boundaries, inventory fields, command defaults and output contracts stable. Extend existing modules for confirmed defects, new models, capabilities, safety, performance and reliability. Obtain maintainer approval for structural changes across layers or incompatible interfaces. Style preferences and tool changes alone do not justify reorganization.
