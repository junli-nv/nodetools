# Developer guide

[Documentation index](README.md) · [中文](DEVELOPMENT.md)

This guide explains current implementation and extension methods. The [standard](BMC-ADAPTATION-STANDARD.en.md) owns requirements, [AGENTS.md](../AGENTS.md) owns agent execution checks, and the [checklist](NEW-MODEL-CHECKLIST.en.md) maps the work. Historical observations live in [hardware validation notes](HARDWARE-VALIDATION.en.md), not in the normative rules. Use a report template only when a report is requested.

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


English | [中文](DEVELOPMENT.md)

This document explains nodetools' design, module responsibilities, how to extend
it, and how to verify changes, for future development.

Use stable product models for directory/adapter names; retain raw reported identity and BIOS/BMC versions separately. See [MODEL-01](BMC-ADAPTATION-STANDARD.en.md#MODEL-01).

## Documentation writing requirements

- State the conclusion first, followed by applicable conditions, operating requirements, validation results and outstanding work.
- Use professional, objective and direct technical language. Avoid double negatives, rhetorical questions, colloquial expressions, conversational rebuttals and repetitive explanations.
- State supported scope, limitations and required actions explicitly. Use clear validation states such as “verified”, “pending validation” and “unsupported”, with the applicable model, firmware, capability and evidence scope.
- Record implementation, offline regression, hardware reads, write activation and performance separately. Distinguish facts, hypotheses and open questions, and keep both languages consistent.

### README scope

Keep the README focused on project purpose, installation and minimal configuration, common queries and documentation links. Maintain command options and complete workflows in the command reference, implementation and model adaptation details in the developer guide, support coverage in the support catalog, and hardware results and historical conclusions in validation records. Update both READMEs when the project purpose or quick-start workflow changes; update the relevant topic documents for other changes.

## 1. Background and goals

Early GB200/GB300 management scripts were maintained separately by OEM,
including `nodefan.*`, `nodepsu.*`, `nodemon.*` and `pspower.*`, with multiple
implementations of equivalent functions. nodetools provides a unified command
family. Sensor and role-status commands retain the established prefix naming:

- Sensor and role-status command name = prefix + subject: **prefix names the role**, **subject names
  the object**;
  - `node*` → compute tray, `nvsw*` → NVSwitch, `ps*` → power shelf;
  - subjects: `fan` / `psu` / `temp` (sensors) and `power` / `eventlog` /
    `inventory` (info);
  - examples: `nodepsu`, `pspsu`, `nodepower`, `nvswinventory`.
    GBXX uses all three prefixes; BXX only needs `node*`.
- Read paths form a **fallback ladder**, so one implementation covers every ODM;
- Devices, credentials, roles and ODM all come from the inventory plus runtime
  probing, never hardcoded in scripts.

Three subject groups are implemented: **fan / psu / temp** (sensors, one set per
role), **power / eventlog / inventory** (info, one set per role) and
**boot / bootorder / netboot / macs / bios** (boot, compute only). The
structure also supports implemented BMC/FRU/task/firmware queries, nodeconsole,
nodeos and IB/SPX switch entries. See the [command reference](COMMANDS.en.md)
for their target scopes; sensor prefixes do not determine every management entry.

> The tool's own output is always English; only the docs are bilingual.

### Where the interface knowledge comes from

The Redfish endpoints, control commands and sensor names were derived from
reviewing the existing scripts:

- top-level `nodefan/nodepsu/nodesensors/nodemon`, `func.sh` (GB200 constants),
  `passwd.sh`;
- powershelf / NVSwitch: `psmon`, `pspsu`, `pspower`, `nvswmon`;
- per-OEM templates: `oem/{ami,byd,dell,dgx,gb200,gigabyte,lenovo,smc}/`;
- GB300 variants (Wistron/Gigabyte/SMC/Inventec sensor names and per-sensor
  routing): `nodefan.Wistron`, `nodemon.Wistron`, `nodemon.v2.Wistron`,
  `nodemon.ipmi.Wistron`, `pspower.Wistron`.

> Before changing an interface, go back and read the matching script to confirm
> the fields; do not guess from a field name.

## Command dispatch

A command name is **prefix (role) + subject**. Sensor commands come from
`arguments.SENSOR_COMMANDS` (`config.ROLE_PREFIXES` × `SUBJECTS`); info commands
come from `arguments.INFO_COMMANDS` (the subject→supported-roles table in
`config.INFO_SUBJECTS` × `ROLE_PREFIXES`), so a subject that only exists for
some roles is expressible. The two forms are equivalent:

```sh
./nodefan cp[01-18]           # argv[0] is the command; main() dispatches by basename
nodetools nodefan cp[01-18]   # or as a subcommand
```

`nodelist`/`nodeping` are role-agnostic and cover the whole inventory
(`list`/`ping` are aliases). **Only `nodelist` needs no argument**: a bare call
lists everything and exits 0. Every other command (including `nodeping`)
requires arguments; a bare call (`len(argv)==1`) makes `main()` print that
command's full help to stdout and exit **0** — this is help, not an error (no
stderr output, no nonzero code), and it does not fall back to the whole group.
Role commands resolve via `commands.context._role_hosts`: when a noderange is named,
resolution happens first and is then filtered by role (cross-role hosts are
skipped with a notice); use `--all`/`--group` to select the whole role group.

## 2. Architecture overview

```
nodetools (launcher)
  └─ nodetools_runtime.cli
       ├─ arguments.py   parse args
       ├─ inventory.py   parse/generate inventory
       ├─ Inventory.select   selectors → host list
       ├─ reach.py       BMC ICMP reachability (list/ping)
       ├─ scan.py        Redfish endpoint scan + cache (the only cache writer)
       ├─ console.py      nodeconsole: IPMI SOL (legacy port + pty session)
       ├─ runtime.py     parallel engine: build Device, run caps/control (read-only)
       │    ├─ model.py       role/ODM lookup (odm_for) + classify
       │    ├─ caps/*.py      sensor collectors (fallback ladders)
       │    ├─ subjects/*.py  info subjects (power/eventlog/inventory, line output)
       │    ├─ oem/vendors/<vendor>/generic|hgx|nvl/*       ODM differences (extra paths + control + info overrides)
       │    └─ transport/*.py Redfish / IPMI / SSH primitives
       └─ report.py      output formatting (sensor CSV/summary + info lines)
```

AMI MegaRAC is a BMC firmware adapter at `oem/vendors/ami/hgx/__init__.py`, not a separate communication protocol. Do not create a separate `protocols` directory for it. Redfish, IPMI and SSH communication belongs in `transport/`. Selecting the AMI fallback does not identify the system vendor or certify additional models.

Data flow of one invocation:

```
argv
 → Inventory.from_file(inventory.ini)         # groups + vars + defaults
 → selection.select(...)                       # name/group/pattern → Host[]
 → Runner.run(hosts) / InfoRunner.run(hosts)  (ThreadPoolExecutor)
     per host: resolve role creds → build Redfish+Ipmi → Device (+ scan profile, None if uncached)
           ├─ sensor --action: read ODM from profile → oem.get(odm).fan_control
           ├─ sensor otherwise: caps.collector_for(cap)(device) → readings[]
           └─ info: compute reads ODM from profile → subjects.handler_for(subject)(device, action)
 → report.render(results)                      # sensor  lines/summary; info  verbatim lines
```

## 3. Module responsibilities

| File | Responsibility | Notes |
| --- | --- | --- |
| `config.py` | constants: subject names, default jobs/timeout, cache dirs, role↔group, prefix↔role, default chassis | tuning entry point |
| `errors.py` | exception hierarchy | `CapUnsupported` means "ODM does not support this action" |
| `core/hostlist.py` | hostname range expansion | see §5, unit-tested |
| `core/inventory.py` | inventory parsing + `hosts.list` generator | syntax in §5 |
| `Inventory.select` | selector parsing (group/name/pattern) | selects only what you name |
| `core/reach.py` | BMC ICMP reachability | used by `list`/`ping`; no credentials |
| `core/scan.py` | probe collection endpoints, record per-chassis capability map + device identity/ODM | **the only cache writer**; others read via `rung_chassis`/`odm_for` |
| `core/model.py` | `Device`, `classify`, `odm_for` (reads the scan profile's ODM) | `unknown` when uncached; commands never probe |
| `transport/redfish.py` | Redfish `get/get_raw/post/patch` | `verify=False`, 3s connect timeout |
| `transport/ipmi.py` | ipmitool wrapper, `sdr` / `raw` | two password modes, see §5 |
| `oem/vendors/dell/hgx/racadm.py` | Dell racadm | `available()` returns False when missing |
| `caps/common.py` | Reading construction, health/speed/num, collection/sensor enumeration, `rung_chassis` | shared helpers |
| `caps/{fan,psu,temp}.py` | fallback ladders for the three sensor caps | see §4 |
| `subjects/common.py` | info helpers: `resource`/`entries`/`log_lines`/`column_t`/`jq`/`post`/`patch` | shared line-output helpers |
| `subjects/{power,eventlog,inventory}.py` | handlers for the three info subjects; nvsw dispatches to the ODM `nvswitch_power`, ps uses fixed NVIDIA paths, compute dispatches to ODM | see §4b |
| `subjects/{boot,bootorder,netboot,macs,bios}.py` | handlers for the five boot subjects (compute only), dispatching to `device.odm.<subject>` | see §4c |
| `commands/console.py` | `nodeconsole`: `_argv`/`open_one`/`close_all`/`attach` (IPMI SOL: legacy port + pty session) | see §4d |
| `oem/base.py` | Shared IPMI, Redfish, boot and formatting helpers | Unimplemented OEM operations raise `CapUnsupported` |
| `oem/vendors/<vendor>/generic|hgx|nvl/<model>.py` | per-ODM control actions / extra chassis / info overrides | reading mostly uses the generic ladder |
| `core/runtime.py` | `build_device` (+ scan profile), parallel `Runner`/`InfoRunner`, `Scanner`, error isolation | per-host try/except |
| `core/report.py` | sensor lines/summary (field order per subject) + info lines (`format_lines`) | keeps `grep -v ,OK` working |

### OEM tools

Keep vendor installers, dependency checks and wrappers beside the consuming platform adapter. Dell HGX owns RACADM and Lenovo HGX owns OneCLI. NVL must not inherit HGX controls. Test missing tools, single invocation, failure and timeout without touching hardware.

## 4. Collection ladders (fallback order)

Each capability "tries in turn and returns the first backend that has data",
implemented with `caps.common.first`. Fallback must preserve capability scope and validate resource identity and complete results.

- **fan**: `ThermalSubsystem/Fans` (per member `.SpeedPercent.SpeedRPM|Reading`)
  → `Thermal.Fans[].Reading` → `Sensors` (name contains `fan`) → IPMI
  `sdr type Fan`.
- **psu**: `PowerSubsystem/PowerSupplies` (values `PowerMetrics.InputWatts`
  etc.; powershelf state from `Oem.deltaenergysystems.Power` → `On/Off`)
  → (powershelf) Delta `Oem/deltaenergysystems/AllSensors`
  → `Sensors` (name contains `psu/hsc/pwr`) → IPMI `sdr type Power Supply`.
- **temp**: `Thermal.Temperatures` → `ThermalSubsystem/ThermalMetrics`
  → `TelemetryService/MetricReports` (name filtered by temp keywords)
  → `Sensors` (name/`ReadingType` contains temp) → IPMI `sdr type Temperature`.

Every ladder walks `chassis_list(device, DEFAULT_CHASSIS)`, i.e. "detected
chassis + `config.DEFAULT_CHASSIS`", so `Chassis_0` / `1` / `System.Embedded.1`
/ `DGX` / `PDB_0` / `PowerShelf_0` all match. When a scan cache exists it walks
`rung_chassis(device, key)` instead: only the chassis whose key is non-empty or
present in the cache, short-circuiting when the cache says the endpoint is
absent (see §5 "Scan cache").

**Unified Reading**: `{id, name, value, health}`. health is
`.Status.Health or .Status.State or "Unknown"`; powershelf is special-cased to
`On/Off`.

## 4b. Info subjects (power / eventlog / inventory)

Info subjects are **line-oriented**: a handler returns a list of **complete
output lines** (already prefixed with `<node>: `; eventlog tags BMC/HMC with
`[BMC]`/`[HMC]`), and `report.render` detects a `lines` key and prints them
verbatim instead of the CSV/summary model (see `report.format_lines`). The goal
is to match the legacy scripts verbatim so existing pipes like `grep -v ,OK` and
`awk -F:` keep working.

Dispatch rules (`subjects/{power,eventlog,inventory}.py`):

- `runtime.InfoRunner` selects an adapter by platform, OEM, device role, and generation.
- `Oem` supplies ordinary IPMI power and shared protocol helpers. Unknown devices cannot inherit NVIDIA log clearing, switch or shelf resets, GB BIOS formatting or AMI virtual media.
- `vendors/nvidia/nvl/tray.py` holds the GB compute log, MAC and BIOS methods used by NVIDIA, Inventec and Wistron. Only the NVIDIA reference adapter owns the legacy infrastructure paths. Explicit resource selection and product routing remain separate. Compal NVSwitch discovery can read `Systems/Self`. No `FullPowerCycle` fallback is enabled.
- Adapters opt into AMI media operations. Lenovo GB300 reuses the empty-collection status formatter. Each product's Delta shelf handles its own power state when standard Health is absent.
- Verify zero writes for unsupported actions. Require the advertised NVIDIA AUX target and reset type. Keep vendor-specific reseat and BF3 checks in the responsible adapters. Compare requests, command arguments, output and errors before and after migration.

Before changing an info subject, **re-read the matching legacy script** to
confirm the endpoint, fields and separator (space / comma / tab / `column -t`
alignment); do not guess. `subjects/common.py`'s `column_t` approximates
`column -t`, and `jq`/`jq_out` approximate `jq` (mind the quoting difference
between `jq -r` and `jq`, e.g. the quoted `PowerState` in SMC/NVSwitch).

## 4c. Boot subjects (boot / bootorder / netboot / macs / bios / vm)

Compute-only subjects dispatch through adapter interfaces. Proprietary endpoints and response semantics belong to vendor implementations.

- `nodeboot`: one-time override, IPMI by default; explicit Redfish checks the selected System and supported targets.
- `nodebootorder`: persistent order and option names/paths; pending and one-time overrides remain distinct.
- `nodemacs`: enumerate complete NIC/port MAC records, preserving OEM fields, default scope and device order; follow [CAP-MAC](BMC-ADAPTATION-STANDARD.en.md#CAP-MAC).
- `nodebios`: active/pending queries; set/base/opt are separate controls with capability/registry checks, staging and complete readback.
- `nodenetboot`: read-only PXE listing by default; prefer preflights the selection and checks conflicts/readback. Common Plan defines read/request/description/comparison; SMC/Aivres own vendor plans.
- `nodevm`: status is read-only; every mount/insert first completes vendor vm_prepare, confirming an active service and safe slot. Enable/mount/eject are writes; ambiguous responses do not permit blind retries.

Redfish transport supports request headers; preserve ETag and required preconditions. See the BIOS and RemoteMedia preparation sections for the full workflows.

## 4d. Console (nodeconsole)

Compute acceptance (CAP-CONSOLE) requires a real host serial prompt or output and verified cleanup after Ctrl-] on at least one authorized backend. A BMC shell alone is insufficient. Use `nodeconsole HOST open --console --no-log --no-reconnect` on an available port. This mode skips pre-deactivation. Legacy IPMI open can disconnect another session. IPMI and SSH logs omit local input but may contain remote echoes.

`nodeconsole --ssh` opens the BMC serial endpoint with OpenSSH using the same single-node and PTY session rules.

`nodeconsole` is not part of `SENSOR_COMMANDS`/`INFO_COMMANDS`; it is a dedicated
subcommand in `arguments`, handled directly by `commands.operations._cmd_console` (dispatched
before the info-command check). `console.py` depends only on `transport` and
`runtime` (never touching sensors/subjects) and has two paths:

- **legacy port** (default): `open` runs `sol deactivate` (cipher 17) then
  `sol activate usesolkeepalive` (cipher 17, `-N 5 -R 5`), **inheriting the
  terminal stdio** to take over; with several nodes only the first is used.
  `close` runs `sol deactivate` (no cipher, no `-N/-R`) in parallel via
  `ThreadPoolExecutor(jobs)`, merges stdout+stderr and prints `<node>: <line>`,
  skipping empty lines (matching the legacy `xargs -I {} printf`). `_argv` builds
  `ipmitool -I lanplus -H ... -U/-P` (`-E` + `IPMI_PASSWORD` with `--ipmi-env`).
- **`--console`/`--interactive`**: `attach` uses `pty.fork()`+`execvpe` to run an
  interactive SOL, records JSON Lines (`_Log`, default
  `logs/sol_<label>_<stamp>.jsonl`, 0600), and `_relay` does raw-terminal relay
  treating `Ctrl-]` (`\x1d`) as a local detach; after a drop it reconnects per
  `--reconnect-attempts`/`--reconnect-delay` (reconnect is on by default for
  `--console`). It requires exactly one node and a TTY on stdin/stdout, else rc 2.
  `_reap` sends the `~.` exit sequence and reaps the child.

> Deviation from the legacy script: the old `nodeconsole` exits 1 with no args;
> the framework convention prints usage and returns `rc 0` (as with other
> commands).

## 5. Key conventions

### Development principles (must follow)

- **`#` comments**: `inventory.ini` (and its template/generator) keeps `#`
  comments, consistent with the legacy `hosts.list`/INI habit. A line starting
  with `#` (or `;`), or anything after an inline `#`, is ignored; both parsing
  and generation must follow this, as must any future manifest/config file. Do
  not introduce `//`, `--` or another style.
- **Always parallel**: every "per-node" operation (fan/psu/temp/control/`ping`…)
  must be parallel across nodes, equivalent to the legacy `xargs -P` (default
  `jobs=18`); **never serial**. Within a single node, ladder fallback is ordered
  by nature, but nodes must not queue behind each other. Always go through
  `runtime.py`'s `ThreadPoolExecutor(max_workers=jobs)`.
- **hostlist round-trip**: support both SLURM-style **expand** (`expand`, fed to
  operations) and SLURM-style **compact** (`compact`, the default `list`
  output), with `expand(compact(x)) == x`.

### BMC model adaptation standard

Normative requirements live in the [BMC adaptation standard v1.7](BMC-ADAPTATION-STANDARD.en.md) for new models, existing cleanup, shared optimizations and firmware review. Use the [checklist](NEW-MODEL-CHECKLIST.en.md) and [blank template](templates/new-model-onboarding.en.md) by clause. Separate implementation, automated, read/control hardware and physical bulk acceptance. Default inspection is read-only; power defaults to state queries only. Keep implementation details here and in code rather than duplicating gates.

Future additions, remediation and refactoring must follow vendor-first organization and the [migration plan](BMC-ADAPTATION-PLAN.en.md): NVL GB200/GB300 each account for all three roles, with compatibility, coverage and existing-sample replay gates.

### Purpose and priority of saved Redfish samples

Samples exist to reproduce verified models offline, develop adapters and catch
regressions from shared changes. Before model remediation or shared changes,
inspect matching archived model/role/firmware/layout evidence. Reuse existing
samples through real Runner/CLI strict replay for exact requests, complete readings,
pagination, errors and fallback, then capture only uncovered scope. Do not require
every model or every machine to be tested live again.
Documentation defines checks; captured responses/write records and executable
replays provide the corresponding behavioral evidence. Read-only snapshots do not
prove physical writes. Existing write records can replay protocol handling; missing
physical control, activation or scale evidence remains unverified. Older/different
firmware samples may regress compatibility without expanding certification scope.
Report which samples/capabilities were replayed, results and remaining evidence gaps.

### Agreed directory and change constraints

Follow [ARCH-01](BMC-ADAPTATION-STANDARD.en.md#ARCH-01), [LAYER-01](BMC-ADAPTATION-STANDARD.en.md#LAYER-01), [DATA-01](BMC-ADAPTATION-STANDARD.en.md#DATA-01) and [INVENTORY-01](BMC-ADAPTATION-STANDARD.en.md#INVENTORY-01). The standard owns layout and change-governance rules. The migration plan tracks implementation work; historical results are not current requirements.

### Shared framework and vendor adapters

#### OEM ownership and inventory design

The [refactoring record](history/REFACTOR-PLAN.md) documents the completed migration. Apply these principles to new and migrated code. Existing paths and inventory semantics remain valid during migration.

- Share CLI handling, selection, concurrency, deadlines, output, credentials and protocol primitives. Keep endpoints, field interpretation, controls and restrictions in adapters. Allow local duplication. Extract stable behavior only where multiple implementations use it.
- Use a `vendors/<vendor>/<platform>/` package with an `__init__.py` entrypoint for Generic, HGX and NVL. Each vendor maintains directories for its supported platforms. Keep simple implementations in the entrypoint and split additional functionality into modules within that package. Organize HGX functionality by vendor. Override or disable individual operations by model. Never fall back after an explicit denial. A GPU generation change alone does not require a new stack. Keep Dell RACADM installation notes, dependency checks and calls under dell/hgx/ and independent of NVL.
- Organize NVL by system vendor, model and role, for example smc/nvl/gb300/powershelf.py. Maintain Compute Tray, NVSwitch and PowerShelf independently for GB200 and GB300. Resolve component suppliers inside the model. Never infer suppliers from generation alone.
- Share behavior only when its semantics, failure handling and reasons for change are stable across vendors. When in doubt, keep it with the vendor and model. PowerShelf implementations may repeat across vendors or models so each can change independently.
- Route Generic and HGX by vendor and platform with compute as the default role. Allow mixed models per group. Common operations need no server, CPU or GPU identity probe. Add no identity cache or bulk discovery command. Test the request sequence with an empty cache.
- Reuse BIOS attributes read by the operation. Check semantics, writability, allowed values and dependencies. Skip matching values. Fetch additional data only when required. Preserve identity and applicability checks for specialized presets and hazardous operations.
- Keep multi-vendor Generic, HGX and NVL groups active together in one `inventory.example.ini`. Use `platform=nvl gpu=gb200` or `platform=nvl gpu=gb300` with `role` for NVL. Group names need no generation. Test routing for the full example and single-vendor subsets.
- Require effective `oem` and `platform` values for every device. Allow group and global defaults. Use the system vendor as `oem`. Remove `generation` and `product_vendor` from inventory without aliases.
- Require `--oem` and `--platform` for import. Process three-column hosts.list files in separate vendor and platform batches. Reject unknown labels and vendor or role conflicts. Parse the four passwd.sh assignments without executing the script or contacting BMCs. Preserve manual edits and make imports idempotent.
- Route PowerShelf requests directly to the certified system vendor, model and role implementation. Skip supplier probes for routine reads. Record supplier, component model, firmware and interfaces. Block specialized controls without sufficient evidence.
- Require explicit Redfish credentials on BMC-managed roles and explicit IPMI credentials on compute. NVSwitch and powershelf may omit both IPMI fields; otherwise require the pair. NVOS uses separate OS credentials. Host settings override group and global defaults. Retire `bmc_user` without an inventory alias.
- Code reuse confers no certification. Verify evidence by model, role, firmware and capability. Deny writes on conflicting identity or unsupported operations. Test shared changes across vendors and generations. Keep verified reads free of unrelated discovery requests.

#### Migrating a validated legacy implementation

When the operator confirms prior hardware validation, use that implementation as the migration baseline.
Record source files and SHA256 hashes. Compare actions, endpoints, parameters, ordering, output and
side effects. Validate migration through independent baseline tests, real CLI regressions and existing
snapshots. Preserve prior hardware results and identify device operations not repeated in this change.
Track migration completion separately from new model, firmware or control certification.
Complete migration against the confirmed baseline when hardware is unavailable; repeated hardware
reproduction is not a delivery prerequisite. Document conversion of obsolete interfaces, implicit resets
and site credentials to the agreed contracts.

HGX and NVL OEMs own fan parameters and steps through `fan_control_profile()` or `fan_control()`.
Preview and execution use the same profile. Common code handles interfaces, transport and budgets.
Account operations, full telemetry, BF3 previews and log actions also dispatch through adapter hooks;
common dispatch does not interpret vendor fields. See the [per-file migration map](OEM-CROSSWALK.md#hgx-current).


Each OEM owns the default `nodemacs` query and vendor format; `bmc_macs()` may organize management reads internally. One default invocation retains the legacy host and BMC records. Preserve explicit resource selection and `--no-cache` semantics. Gigabyte owns the Manager-to-fan-chassis rule
in its `fan.py`; the shared fan collector calls the optional `fan_read(device)` hook.
The optional `monitor_power_fallback(device)` runs after the preferred OEM Redfish power
read misses and before generic discovery. Gigabyte owns SYS_POWER, units, numeric validation
and scope restrictions. Other adapters retain their existing behavior.

#### Existing implementation

Follow standard v1.7 LAYER-01, DATA-01 and INVENTORY-01. Keep vendor implementation out of common layers; powershelf is model-local. Use docs/hardware/ and the single inventory.example.ini.


- **The shared layer defines the compatibility contract.** Command dispatch,
  adapter base classes, shared transports, and data models form the framework.
  The contract covers existing arguments and defaults, adapter inputs and return
  values, output structure, error semantics, and fallback behavior. Follow these
  interfaces and conventions when adding a vendor or model.
- **Keep vendor-specific behavior in the adapter.** Use existing extension points
  for vendor endpoints, field mapping, firmware differences, and capability checks.
  Register adapters by platform, OEM, role, and generation, and follow the shared
  contract. For example, Lenovo GB300 enriches `nodebootorder` with names and paths
  from `BootOptions` in `oem/vendors/lenovo/nvl/gb300/compute_tray.py`, within that adapter's scope.
- **Justify shared interface changes and verify compatibility.** Explain why the
  existing extension points are insufficient. Identify affected callers, adapters,
  and external behavior. Document migration when conventions change. Avoid compatibility-only options. Test the target model, add or run
  regression tests for affected existing implementations, and validate representative
  hardware as described in section 7. Record cases where hardware is unavailable.
  Results from one vendor apply to the models tested for that vendor.
- **Review scope under [LAYER-01](BMC-ADAPTATION-STANDARD.en.md#LAYER-01).** Check the model implementation first, then the vendor adapter, then shared code.
  For shared workflow changes, compare request targets, counts, retries and fallbacks across affected models and vendors.
  Verify that rejected operations stop at the same step without writes. For example, when adding dual-BMC detection for one model,
  check that other vendors' requests previously rejected at Managers still stop there without enumerating Systems.

### inventory syntax and precedence

Set `oem` to the system vendor. Set `platform` to `generic`, `hgx` or `nvl`. Generic and HGX default to compute. NVL requires `role=compute`, `role=nvswitch` or `role=powershelf`. Names are arbitrary. Host settings override group settings, which override `[all:vars]`.

The optional `gpu` field is recommended. It accepts `b300`, `l20`, `rtx` or a custom label. Only `platform` sets the architecture. A registered `oem + platform + gpu` combination selects a dedicated implementation. Other combinations use the family fallback. For Dell XE9780 use `oem=dell`, `platform=hgx`, `gpu=b300`. Import accepts `--gpu b300`. Omit `system_model`, `generation` and `product_vendor` from inventory.

**HGX model differences.** `oem` and `platform` select `oem/vendors/<oem>/hgx/`. Share BMC behavior across that vendor’s HGX systems. Keep only verified differences in `models/`. Multiple server models with the same GPU can share one implementation and inventory configuration when their BMC behavior agrees.

Inventory currently rejects `model`. Consider adding it as an optional field only when tests show that systems with the same `oem + platform + gpu` require different handling. For example, a future `model=xe9780` would map to `dell/hgx/models/xe9780.py`. Resolve each capability in order of precedence from the model override to the certified GPU implementation, the vendor’s shared HGX implementation and the standard protocol implementation. Retain hardware identity checks for writes.

Compute nodes require explicit Redfish and IPMI credentials, even when identical. NVSwitch and power shelves may omit both IPMI fields; otherwise provide the pair. NVOS/OS SSH uses separate `os_user` and `os_password`. Rename `bmc_user` to `bmc_username` and `generation` to `gpu`; remove `system_model`, `model` and `product_vendor`. For NVL keep `platform=nvl`, the system vendor in `oem` and an explicit `role`. Back up the original and validate a separate candidate before switching. The following example supplies compute-group credentials.

```ini
[compute:vars]
bmc_username=root
bmc_password=CHANGE_ME
ipmi_bmc_username=root
ipmi_bmc_password=CHANGE_ME
```

[Inventory](COMMANDS.en.md#inventory)

### hostlist expand and compact

Self-implemented (no external GPL tools), bidirectional SLURM/scontrol style:

- `expand` (fed to operations): `node[01-03]`, `node[1-3]`, `gpu[001-003,007]`,
  `x{8..10}`, nested brackets, top-level comma separation, de-duplicated and
  order-preserving. Ranges zero-pad to the low-end width. Top-level comma
  splitting ignores commas inside `[]`/`{}` (`n[01,03-05]` is a single
  expression).
- `compact` (the default `list` output): folds a set of hostnames into
  `vdc1-pro2-n[03-10]-gpu-cp-[01-18]`, equivalent to the legacy `nodelist`'s
  `pshbak -c`. Guarantees `expand(compact(x)) == x`.

`nodelist` output matches the legacy script: one line per role, the role name
right-aligned in 15 columns (using the hosts.list DeviceType: `PhysicalNode` /
`Switch` / `PowerShelf`):

```
   PhysicalNode: nfs01,vdc1-pro2-n[03-10]-gpu-cp-[01-18],...
         Switch: vdc1-pro2-n[03-10]-gpu-nvl-[01-09],...
     PowerShelf: vdc1-pro2-n[03-10]-gpu-pwr-[01-08],...
```

`nodeping` output matches the legacy `dshbak -c`: grouped by status, each group
printing a `----` fence, the compacted hostlist, a fence, then the status line
(`BMC pingable` / `BMC unreachable` / `No BMC IP found`).

Neither prints an extra stderr statistics line, so `nodelist 2>/dev/null` is
byte-identical to the legacy script.

The legacy `nodeping` flow was "compact and save, then expand and ping each
one"; this tool likewise accepts the compacted expression (with in-bracket
commas, multiple ranges) directly as a selector for `ping` or a check command.

### Host selection

Selectors support: group name / single hostname / hostlist pattern, comma-mixed.
For sensors and role-status commands, the role is decided by the **command prefix** (`node*`/`nvsw*`/`ps*`); compute /
nvswitch / powershelf have distinct sensor scopes; NVSwitch has no fan command. Results must not be mixed, hence:

- no arguments → help; use `--all` or `--group` for a role group;
- with a noderange → resolve first, then filter by role (cross-role hosts are
  skipped with an stderr notice);
- `nodelist`/`nodeping` are role-agnostic and cover the whole inventory.

```sh
reachable=$(./nodeping --long vdc1-pro2-t10-gpu-cp-[01-18] \
            | awk -F: '/pingable/{print $1}' | paste -sd, -)
./nodetemp "$reachable" --errors-only
```

### Platform, OEM, role and cache

`oem.for_device` selects an adapter using the system OEM, platform and role. For HGX, `gpu` can identify a unique registered model when hardware identity is absent. For NVL, register each product and role under the system OEM. Select component implementations within that product. Internal evidence fields do not belong in inventory.

Use verified direct reads first. Respect explicit resource IDs and limit discovery to missing information. Review the [NVIDIA RMS hardware list](https://docs.nvidia.com/rms/documentation/reference/hardware-compatibility-list/) for device identities and interfaces. Qualify each write against the specific device and firmware before registering it.

Public BMC interface references

- [NVIDIA NVSwitch Redfish URI list](https://docs.nvidia.com/networking/display/nvidiaswitchbmcusermanualv8800021040/supported%2Bredfish%2Bscheme%2Buris)
- [Lenovo GB300 NVL72 management interfaces](https://pubs.lenovo.com/gb300-nvl72/management_options)
- [HPE GB300 NVL72 BMC Redfish](https://support.hpe.com/hpesc/public/docDisplay?docId=sd00007150en_us&docLocale=en_US&page=GUID-1D3E5F93-529F-40DD-9E81-3D8DE8FDF8FF.html)
- [Dell XE9780 iDRAC](https://www.dell.com/support/product-details/en-us/product/poweredge-XE9780/resources/manuals)
- [Lenovo HGX B300 XClarity](https://pubs.lenovo.com/sr680a-v4/configure_the_firmware)
- [HPE HGX B300 Redfish](https://support.hpe.com/hpesc/public/docDisplay?docId=sd00007670en_us&docLocale=en_US&page=GUID-2D1518D5-6372-401B-AE97-5F40677DFD0D.html)
- [Supermicro Redfish API](https://www.supermicro.com/en/solutions/management-software/redfish)

### Blackwell compute model coverage

Cross-reference [HGX Certified Systems](https://docs.nvidia.com/certification-technology/certified-systems/nvidia-certified-systems/),
[NVL Qualified Systems](https://marketplace.nvidia.com/en-us/enterprise/qualified-system-catalog/),
and the [RMS compatibility list](https://docs.nvidia.com/rms/documentation/reference/hardware-compatibility-list/).

| Model | Implementation |
| --- | --- |
| NVIDIA DGX B200/B300 | HGX routing. Use `Systems/DGX/SD` if active boot order is missing. |
| HPE XD685 / XD690 HGX | Prefer iLO `Systems/1` on XD685. Discover OpenBMC resources on XD690. |
| NVIDIA GB200/GB300 NVL | Share `oem/vendors/nvidia/nvl/common.py` and retain `gb200` compatibility routing. |
| HPE GB200/GB300 NVL72 | `oem/vendors/hpe/nvl/common.py` prefers `Systems/System_0` and honors inventory overrides. |
| Cisco UCS C880A M8 HGX B300 | Prefer `Systems/DGX` for reads. |
| Dell XE9712 NVL | Discover AMI and iDRAC resources. Use reported identity to resolve generation. |
| Supermicro NVL | `oem/vendors/smc/nvl/common.py` uses standard read-only discovery. |
| Wiwynn, Aivres, KAYTUS NVL | `oem/vendors/wiwynn/nvl/common.py`, `aivres.py`, and `kaytus.py` use standard read-only discovery. |
| Wistron NVL | Existing Wistron adapter. |

Aivres `KRS8000` / `KRS8000V3` are GB200 and `KRS8500V3` is GB300. Aivres and
KAYTUS keep separate OEM identities. Use `platform=`, `oem=`,
and `system_id=` where needed. Hardware validation is pending for the new
paths. Verify writes separately per section 7.

### Wistron GB300 NVL hardware interfaces

[Historical hardware record](HARDWARE-VALIDATION.en.md#wistron-gb300-nvl-hardware-interfaces).

### HGX B300 hardware interfaces

[Historical hardware record](HARDWARE-VALIDATION.en.md#hgx-b300-hardware-interfaces).

### Command implementation by model and role

| Platform | Required command coverage |
| --- | --- |
| HGX | Implement the applicable compute-node `node*` commands and actions for each model. |
| NVL | For each rack design, cover compute-tray `node*`, NVSwitch `nvsw*`, and power-shelf `ps*`. |

Use the OEM capability checklist below and the existing commands for each role
to track implemented, pending, and unsupported commands or actions. Track
hardware verification separately. For NVL, choose the implementation based on
each rack device's own OEM, model, and management interface. Adapt generations
or models separately when their interfaces differ, including within one OEM.
Reuse standard Redfish, IPMI, or NVOS paths where the interface matches.
Follow section 7 for read-only hardware validation after implementation.

### Adding a power-shelf PMC

Register the component supplier in the system model module. Wistron GB300 uses Delta. Unconfirmed combinations use read-only discovery.

Register supported component identities in that model module and exercise product-role routing through the real Runner. Unknown explicit component identities must fail before I/O. Existing component-only routes are historical entrypoints, not proof of product ownership. Preserve their request contracts without adding compatibility layers.

Record the PMC model, firmware, exact requests, complete readings and separate write evidence. Wistron/Delta and the three operator-confirmed GB300 products retain their [historical scope](NVL-VALIDATION.en.md); selectable Flex/Megmeet/LiteOn variants do not establish new hardware acceptance.

### OEM capability checklist

Use the original nodetools scripts as the baseline. Track compatibility per operation and model. Share standard Redfish reads, and override confirmed OEM differences in the adapter.

| Capability | Read path | Control or remaining work |
| --- | --- | --- |
| BIOS | `nodebios` current values and `pending` settings | Keep existing OEM actions. Qualify individual writes, apply timing, and reboot requirements |
| Boot | `nodebootorder` persistent order, `nodenetboot` boot and PXE data | `nodeboot` one-time override. Qualify persistent ordering and port selection by OEM |
| Assets and firmware | `*inventory` versions, `--details` identity, compute `--gpu`, `nodefru`, `nodefw show` | Qualify full FRU and part numbers by model |
| MAC and network | `nodemacs` host MACs, BMC/PXE for some legacy adapters | Extend BMC/PXE discovery, network settings, and cable diagnostics by interface |
| Temperature, fan, PSU | `*temp`, `*fan`, `*psu`, including health | Fan control is OEM-specific. PSU and temperature are read-only |
| Virtual media | `nodevm` status | Existing OEM mount/eject. Qualify media protocols, enable, and insert per model |
| Logs and tasks | `*eventlog`, `nodetask`, `*inventory --tasks` | Clear on supported adapters. Dell XE9780 supports pending job cancellation and forced queue clearing. Diagnostic bundles remain open |
| Power and console | `*power` state, `nodeconsole` SOL | Qualify main power, AUX power, and BMC restart separately, including rack devices |
| Additional legacy tools | Health monitoring, NVLink/UPHY, chassis and platform sensors | Compare thresholds, telemetry schedules, and alarms per tool |
| Management plane | `nodebmc` identity, firmware, and clock | Qualify `reset` and `time --set` per model. Extend account and network settings per model |

Task lookup only reads state. A single-ID cancellation cannot represent a queue-wide operation. The CLI routes cancel_task and clear_task_queue to OEM adapters. Unsupported adapters reject both. Only Dell XE9780 implements these actions. Keep RACADM and job state checks in Dell HGX.


`scan` also probes chassis endpoints and writes a capability map. Its cache key uses vendor, manufacturer, model, available firmware versions and explicit inventory overrides. Normal commands only read the map. With no map or `--no-cache`, they still read device identity and discover sensors live.

### Scan cache (scan)

A single BMC fans out over dozens of chassis, and which chassis has which
collections is **vendor-specific and not always declared in the detail**
(Wistron's `Sensors` collection never appears in its chassis detail). So `scan`
probes the collection endpoints directly and records, per chassis, the member
counts of `Sensors`/`Fans`/`PowerSupplies`/`Temperatures` and whether the legacy
`Thermal`/`Power` singleton objects exist — plus the identity/ODM — writing to
`~/.cache/nodetools/scan/<identity>.json` (`SCAN_CACHE_VERSION`; bump it on
structural change to avoid misreading old files). This is the tool's **only
cache**, and it is **per machine type**, not per address.

fan/psu/temp walk only the chassis that can answer their ladder via
`common.rung_chassis(device, key)` (falling back to live discovery when there is
no cache, unchanged behavior): `Fans`/`PowerSupplies`/`Sensors`/`Temperatures`
by count > 0, `Thermal`/`Power` by existence. Measured on compute nodes: `fan`
0.9 s vs 11 s live, `psu` 8 s vs 22 s, `temp` 7 s vs 17 s. Re-scan any one node of
a type to refresh its template; `scan --clear` deletes it.

### Endpoint selection for all management commands

Apply this rule to every command that talks to a device, including status
queries and control actions. It covers compute trays, NVSwitch trays, and
power shelves through Redfish, IPMI, or OS interfaces.

1. **Use the configured endpoint directly.** Select an adapter from the
   system OEM, platform, optional GPU and role in inventory. Keep fixed interfaces
   in the adapter for the model and validated firmware. Inventory may specify
   the resource instance with `system_id`, `manager_id`, or `chassis_id`.
   Once the target is known, read or act directly through the known interface
   and skip identity or collection probes unrelated to the operation.
2. **Reuse templates for variable layouts.** Use `scan` to discover and save
   machine-type templates. Discover only the resources needed when neither
   inventory nor a valid template identifies the target. Use the capability's
   fallback or rediscover when a fixed endpoint is no longer valid. Refresh
   with `scan`, or verify live using `--no-cache` where supported.
3. **Validate writes.** Reuse known paths and perform the target, resource,
   parameter, and task or state checks required by the action. Stop if the
   target cannot be confirmed. If the write outcome is uncertain, read the
   task or state before deciding whether to retry.
4. **Verify each command.** Preserve the command interface and output format.
   Test request counts with complete configuration, fallback when configuration
   or endpoints are missing, and readback after writes. Handle endpoint
   differences in the vendor adapter.

For each new model, review every applicable command and action by role.
Implement direct access for verified fixed endpoints and document the matching
`platform` and `oem` values in the inventory template. Include `gpu` for model selection and `role` for NVL. When
resources vary by device, discover only the collections the command needs.
Record request counts and test fallback and output completeness before merging.

Lenovo GB300 `nodefan` is an implemented read-only example. With `platform=nvl gpu=gb300`,
`oem=lenovo`, and `role=compute` in inventory, the adapter uses
`inventory_fixed_caps` to skip startup discovery for `fan` and sends one GET
to `/redfish/v1/Chassis/<chassis_id>/Thermal`. The default is `Chassis_0`.
One response supplies all eight PWM and sixteen RPM readings.

On Wistron GB300 compute trays, `nodefru` uses Redfish IDs to distinguish multiple systems. When the model is unavailable, `nodemon` uses the configured OEM and GPU. `nodetemp` displays null SSD temperatures as NA after confirming that the sensor is absent. See the [validation record](HARDWARE-VALIDATION.en.md#wistron-gb300-20261216) for hardware coverage.

### Direct-read certification completion criteria

`AGENTS.md` makes the endpoint-selection rule a repository requirement.
`docs/certified-reads.json` records evidence per model, firmware and capability.
Passing one capability does not certify the entire model, other commands or writes.
Legacy adapters are not automatically recertified by this review.

For a new or changed certified capability:
- Exercise `runtime.Runner`, device construction, adapter selection and collection.
  Assert the complete ordered request list and count with full configuration.
  Parser-only tests are insufficient. Normal reads must not rediscover the root,
  Managers or unrelated collections.
- Test missing resources, wrong IDs/types/units, non-finite or incomplete readings,
  valid zero values, health alarms and explicit resource selection.
- Verify real-device output, firmware and request counts, update evidence and
  unverified scope, and run the full regression suite. Generic discovery returning
  values is not certification. Do not relax request-count assertions to hide a regression.

`tests/test_direct_read_contract.py` checks runtime paths using independent transport
fixtures. The GitHub Actions job `direct-read-contract` runs the full suite.
The workflow does not configure branch protection. A required status check must
be enabled in repository settings for GitHub to block merges on failure.

Validated in this review:
- Supermicro GB NVL / GB300, BMC `70.02.02.01`: `nodepsu` directly reads
  `PDB_0_HSC_0_Pwr_0` and `PDB_0_HSC_1_Pwr_0`; two GETs, two tray DC HSC inputs.
  These are not rack AC PSU modules. Separately verified fan/temp/inlet/monitor reads use 1/9/1/2 GETs and return 24/50/1/5 rows. Writes remain unverified.
- Lite-On PF-1333-7RB and PF-1333-9RB, PMC CM-14MP-1RB / `r1.3.9`:
  retain separate hardware evidence while reusing the verified layout.
  For the internal LiteOn GB300 component replay, fan and default PSU
  reads each use one GET for six rows; PSU `--details` uses eight GETs.
  Temperature uses one GET for 21 rows. Merge detailed identity and legacy
  `Power` watts by serial rather than reading value.

The optional shared extension `psu_read_sensors` expresses a fixed list of sensor
GETs. Existing `psu_sensor_chassis` bulk collection reads cannot express the
two-request SMC path. Adapters without the new field retain their existing
collection ladder and CLI. The SMC fixed reader is registered only for
`vendors/smc/nvl/gb300/compute_tray.py`; GB200 and unknown generations keep discovery.

### IPMI password modes

Read-only `Ipmi.power("status")` makes at most three attempts for transient communication errors, backing off for 0.25 and 0.5 seconds. Each process retains its request timeout and remaining node budget. Insufficient budget returns the last error. Generic `run`, `raw`, and power writes are not retried. Explicit backends do not switch protocols. See `tests/test_ipmi_power_retry.py` for transport, budget, and 54-node CLI regressions.

- Default: `-U user -P pass` (matching the legacy scripts).
- Env mode: `--ipmi-env` or `NODETOOLS_IPMI_ENV=1` → `-U user -E`, with the
  password passed via `IPMI_PASSWORD`, never entering the process table.

Precedence: explicit flag > environment variable > inventory.

### Output

Field order is chosen per subject (`report._FIELDS`): fan is
`<node>: <id>,<name>,<speed>,<health>`, psu/temp is
`<node>: <id>,<health>,<reading>`, matching the legacy scripts; spaces/commas
inside fields become `_`, so `grep -v ,OK` works. `--summary` prints
`<node>: <CAP>,<role>,total=N,OK=N,nonOK=N`. Empty results print
`ERROR no readings ...` and exit with code 1.

### BIOS base / opt per model (development contract)

#### Consistent profile structure and shared execution logic (mandatory)

- All OEMs use `OPT_INTEL` / `OPT_AMD` dictionaries of
  `{canonical attribute name: target value}`, with field aliases in `ALIASES`.
  Unsupported CPU profiles must fail explicitly, never pretend support with
  empty dictionaries.
- **Share policy and execution logic; define BIOS fields and values for each
  vendor and CPU.** OEM adapters retain targets,
  field/value mappings, resource paths and justified firmware differences.
- Reuse shared CPU/target identification, field discovery, completeness and type
  checks, registry writability/allowed-value validation, preview, idempotence,
  staging, error handling and complete target readback. Do not copy entire
  workflows for new OEMs. Consolidate existing variants through explicit,
  tested extension points.
- Preserve `nodebios NODE opt --dry-run` and `nodebios NODE opt`. Preview never
  writes. Ambiguous identity or an unresolved required policy blocks writes.
  Evaluate optional candidates individually and explain exclusions. Missing
  firmware option descriptions requires checking matching evidence and established
  OEM mappings; do not abandon supported settings or guess enumeration IDs.
- Preserve real ETag, settings-path and display-value/numeric-ID differences.
  Shared code must not remove required vendor checks. Regression-test existing
  OEM request, output and failure semantics when changing shared behavior.
- Keep one NUMA domain per CPU socket and disable CPU virtualization:
  Intel SNC/VMX disabled; AMD NPS1 with SVM disabled, with extra NUMA splitting
  checked. Formal SPEC results supply candidates, not authority to override
  operator policy or replace hardware acceptance.
- Keep base, opt and explicit manual --set separate. Consolidation must not
  expand base writes or silently override manual settings. Opt never reboots.
  Validate staging, activation, OS topology and performance separately.

Current state: SMC and Aivres/KAYTUS target dictionary naming is unified;
CPU and path checks are shared. Registry handling, preview, staging and
readback still have separate implementations and remain consolidation work.

#### NUMA, virtualization and reference sources

- **The common target is one NUMA domain per CPU socket, with CPU virtualization disabled.**
  Intel uses SNC=Disabled and VMX / Intel Virtualization Technology=Disabled.
  AMD uses NPS1 and SVM=Disabled, with L3 Cache as NUMA and other extra splitting
  disabled. Never use NPS0 to merge sockets. After reboot, verify socket count,
  NUMA domains and CPU/memory membership with lscpu / numactl. Fail explicitly when a required
  control, meaning or disabled value cannot be confirmed; never silently skip it.
  SPEC settings enabling either control cannot override this requirement.
  Manual --set remains an explicit operator choice.
- **CPU reference configurations can be found on the [SPEC CPU website](https://www.spec.org/cpu/).**
  Prefer actual Platform Notes in formal results matched to CPU, OEM, model,
  board and BIOS. Record report ID, URL, adopted values and reasons for exclusions.
  Generic flags describe options and do not prove that a result used them.

- Maintain separate `base` (baseline) and `opt` (candidate optimization) presets
  for each compute model. Implement OEM/model/platform/generation/CPU combinations
  incrementally. Unsupported optimization must fail explicitly, never silently
  read status or reuse another model's settings. Preserve legacy base behavior;
  adding opt must not expand the existing base write set.
- Bare-metal GPU baseline disables SNC and CPU virtualization, retaining NUMA.
  SMC keeps `PowerPerformanceTuning=OS Controls EPB`. Do not force
  `ENERGY_PERF_BIAS_CFGMode` or infer effective OS EPB from its BIOS display value.
- SPEC CPU published submissions are valid BIOS references. Prefer matching CPU,
  OEM and model. Record official URL, report ID, CPU, board, BIOS version and the
  settings actually used. Distinguish submission Platform Notes from generic
  flags documentation: available options do not prove they were enabled.
  Explain socket/memory/SNC/workload differences. CPU scores do not certify a
  GPU-optimal profile.
- Reuse the CLI/transports; keep settings, registry checks and paths in the OEM
  adapter. Provide `nodebios NODE opt --dry-run`. Validate all fields, types and
  permitted values for adopted settings before staging, then read every adopted target back.
  An unmet required policy blocks writes; unavailable optional candidates are reported individually.
  New opt actions never reboot automatically. Track staging, active readback
  after reboot and performance validation separately.
- Every certified/revalidated model MUST retain sanitized real-device samples,
  model/firmware manifests, checksums and executable replays. Validate base and
  opt writes/activation separately. Record source, time, revision, original and
  target values, activation conditions, rollback and exceptions. Software tests
  are not hardware-write or performance certification. Missing evidence remains
  an acceptance gap under the archive gate above.

Initial SMC HGX opt scope: SYS-822GS-NBRT (B200), SYS-822GS-NB3RT (B300).
Targets: WorkloadProfile/SNC/IntelVirtualizationTechnology=Disabled;
PowerPerformanceTuning=OS Controls EPB; LatencyOptimizedMode=Enabled.
Leave LLCDeadLineAlloc, KTIPrefetch and StaleAtoS unchanged, including any
values previously staged. Reapplying opt does not reset these fields.
Do not alter C-states, SMT, memory clocks or MMIO. Base retains its two controls.
SMC HGX now selects this Intel profile by capability rather than model name.
All five string attributes must exist and the firmware registry must permit
every writable target; incomplete profiles fail before any write. Honor
explicit system_id and advertised Bios / @Redfish.Settings links, restricted
to children of the selected resource. Only the two legacy models above on
Systems/1 may use Bios/SD when links are absent. Reject a reported non-x86
architecture. New models also require positive Intel CPU identification from
ProcessorSummary or a complete collection of CPUs linked by the selected
system. Reject unknown or mixed vendors and incomplete collections. Only
the two legacy models may use established Intel hardware evidence when CPU
information is absent. AMD is x86 too: explicitly reject Intel opt on AMD;
AMD opt needs its own profile. Manual --set remains available on AMD.
SMC NVL remains unsupported. Additional models may use capability-based
selection and require independent hardware acceptance. Manual --set remains
independent. Historical eight-setting profile results follow. HGX125 (B200, BIOS 1.5)
passed real opt staging and all eight active-value checks after power cycling.
NUMA changed from 4 to 2; all eight B200 GPUs and Slurm registration were
verified. DRAIN remains set. B300 opt read-only previews passed for four firmware/BIOS layouts; BIOS writes,
activation and GPU performance remain pending.
See hardware/smc/hgx/sys-822gs-nbrt/bios-profiles/ for the sanitized evidence.

Reference: SMC SYS-112H-TN / X14SBH, one Xeon 6760P, BIOS 1.2,
SPEC CPU2017 cpu2017-20250506-48072 and cpu2017-20250506-48074:
https://www.spec.org/cpu2017/results/res2025q2/cpu2017-20250506-48072.html
Use its cache/prefetch settings as candidates; do not copy HPC/SNC=Enabled.
Latency policy separately references Intel 826934 (Xeon 6 Performance and Power
Profiles). Check the current firmware registry before staging any opt values.


#### Per-setting evaluation and adaptation of BIOS optimizations

- Evaluate each SPEC CPU setting independently. Record the basis for adoption or exclusion, and check the [GPU server baseline](CPU-OPTIMIZATION.en.md#bios). Require target GPU workload measurements before adopting SPEC cache or prefetch overrides.
- Reuse saved evidence and offline results first. Use focused research or read-only collection to address gaps affecting the current task.
- Separate required policy from optional performance candidates. One NUMA domain per socket and disabled CPU virtualization are required. An unresolved field or target value blocks writes and must be reported explicitly.
- Evaluate optional settings by field availability, CPU/BIOS applicability, type, permitted values and provenance. Preserve current values for unavailable, read-only, ambiguous or unconfirmed settings, report the reason, and continue adapting supported candidates.
- When firmware option descriptions are missing, establish support using matching model/BIOS responses, vendor documentation and sourced OEM value mappings. Record mapping scope and pending write validation. Enumeration values require traceable evidence; retain original firmware metadata.
- Preview adopted settings, active/pending/target values and exclusions. Validate all required and adopted settings before staging, submit the selected configuration and verify complete readback. Reboot is a separate operation. Record reference selection, staging, activation and performance results separately.
- Complete the adaptation supported by available evidence, and list each remaining issue, its impact and the validation required.

### Aivres / KAYTUS BIOS opt

Select settings individually by CPU and BIOS capabilities. Required Intel policy
disables SNC/VMX and retains NUMA; AMD uses NPS1 with SVM/L3 NUMA splitting disabled.
Exposed node/socket interleaving and virtual NUMA must be disabled. Optional
performance candidates are adopted or excluded individually with reasons.

Prefer firmware BIOS option descriptions. The Intel KR9288-X3-A0-F0-01 /
BIOS 04.00.07 layout also has scoped native string mappings backed by saved
evidence. Do not guess numeric IDs or fabricate firmware metadata. The current seven targets disable SNC, VMX and virtual NUMA, enable
NUMA, Hardware Prefetcher and Latency Optimized Mode, and set KTI Prefetch
to Auto. Scope both prefetch targets to this exact Intel model and BIOS.
Preserve LLC Dead Line Alloc, Stale AtoS and unverified EPB encodings.
The BMC 2.03.ef and 2.03.ee previews covered the previous prefetch values.
The current profile has offline replay coverage.
Only unresolved required policy blocks writes; unavailable optional settings
do not block independently supported candidates. Unknown model/BIOS layouts
cannot reuse the native mapping, and AMD never uses the Intel mapping.

Use advertised Settings links and the parent BIOS ETag, verify every adopted
target and never reboot automatically. Live writes, activation, OS topology
and performance remain untested. Base/manual --set are unchanged.
See [the per-setting sources and scope](hardware/aivres/hgx/kr9288-x3/bios-profiles/README.md).


## 6. How to extend

<a id="shell-prototype"></a>
### Shell prototypes and Python implementation

Use Bash and jq from the repository root. Export the three variables for direct GET. Use `-n` for one inventory node or `-f` for an offline snapshot. Follow the returned IDs.

```bash
export bmc_ip=192.0.2.10
export bmc_username=admin
read -rsp 'BMC password: ' bmc_password
echo
export bmc_password
./rf
./rf Chassis | jq -r '.Members[]."@odata.id"'
./rf -n HGX436 /redfish/v1/Chassis/1/Power | jq '.PowerSupplies[]'
unset bmc_password
```

Compare the six SMC B200 supplies with `nodepsu`. Read IDs and health from the expanded collection and watts from each Metrics link. Quote `$expand` literally.

```bash
(
set -eo pipefail
f=docs/hardware/smc/hgx/sys-822gs-nbrt/redfish-archives/supermicro-hgx-b200-sys-822gs-nbrt-bmc-01.07.07.00-20261218-active.redfish.json.gz
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
./rf -f "$f" 'Chassis/1/PowerSubsystem/PowerSupplies?$expand=.' |
  jq -er '.Members[] | [.Id,.Status.Health,.Metrics."@odata.id"] | @tsv' |
  while IFS=$'\t' read -r id health uri; do
    ./rf -f "$f" "$uri" | jq -er --arg id "$id" --arg h "$health" '
      def watts: if . == null then "NA" else "\(round)W" end;
      "snapshot: \($id),\($h),in=\(.InputPowerWatts.Reading|watts)/out=\(.OutputPowerWatts.Reading|watts)"'
  done > "$tmp/shell"
./nodetools redfish replay "$f" nodepsu > "$tmp/python"
cat "$tmp/shell"
diff -u "$tmp/shell" "$tmp/python"
)
```

Expect six lines and no diff. For a new model, inspect the JSON with jq, try filters with awk and confirm the desired output. Give Codex the prototype, sample output and target OEM. Keep scratch scripts outside Git. Document reusable pipelines in LOG-ANALYSIS. Capture only missing resources. `-x` writes to stderr and exposes the password on a terminal. Keep traces private.

Treat confirmed Shell prototypes and sample output as acceptance criteria. Implement vendor logic in the OEM adapter. Compare identical inputs and test fields, order, units, precision, missing values, zeros and errors. Obtain approval before filtering, sorting, deduplicating or changing semantics.


### Add a sensor subject (beyond fan/psu/temp)

1. Add the subject name to `config.CAPS` (`arguments.SUBJECTS` derives from it).
2. Create `caps/<subject>.py` implementing `collect(device) -> list[reading]`,
   chaining fallback steps with `caps.common.first([...])`; reuse `caps/common.py`.
3. Register it in `caps/__init__.py`'s `COLLECTORS`.
4. For control actions, add a dispatch in `runtime.Runner._control`.
5. `arguments.SENSOR_COMMANDS` auto-generates `<prefix><subject>` per prefix.
6. Add `tests/test_caps.py` cases: build JSON responses with `FakeRedfish`.

If a subject only makes sense for one role (e.g. `inlet`, compute only), do **not**
add it to `config.CAPS`; instead register one explicit `<prefix><subject>` entry in
`arguments.SENSOR_COMMANDS` (still register `COLLECTORS`/`report._FIELDS` as usual)
so no empty commands are generated for the other roles. When a collector needs a
run-time parameter, read it from `device.options` (`runtime.build_device` attaches the
run's `Options`) and add the flag for that subject in `build_parser`.

If the value lives on a single chassis (e.g. `inlet`), do not walk every chassis
with `temp.collect`: a `ThermalMetrics` response is slow for the BMC and fanning
out over one BMC multiplies the latency. Instead probe chassis in
`config.DEFAULT_CHASSIS` priority order and return at the first hit (see
`caps/inlet._find`). Subjects that need no scan template can be listed in
`runtime._PROFILELESS_CAPS` to skip the identity read. Prefer a test in
`tests/test_caps.py` that uses a counting `FakeRedfish` to assert a single request.

### Add an info subject

1. Declare roles/actions/read words in config.INFO_SUBJECTS, INFO_ACTIONS and INFO_READ_WORDS.
2. Add a generic subjects/<subject>.py handler using common validation/output helpers; invoke adapter interfaces for proprietary behavior.
3. Register the handler, public command entries, package scripts and repository launchers.
4. Declare common interfaces on Oem, with vendor/model semantics in the vendor tree. Never add vendor endpoint branches to common handlers.
5. Test real Runner/CLI selection, exact requests, full results, failures and explicit resources. Update help/examples and guides together.

### Add a role prefix

Add `prefix → role` to `config.ROLE_PREFIXES` (e.g. `ib` → `ibswitch`) and the
matching group to the inventory; commands and `_role_hosts` filtering take
effect automatically.

### Add an ODM

1. Start with the standard and checklist; inspect existing matching samples.
2. Add the vendor/model entry under `oem/vendors/<vendor>/generic|hgx|nvl`. NVL models account for compute_tray, nvswitch_tray and powershelf. Reuse an appropriate vendor protocol base; never inherit another concrete model.
3. Register actual identity, role, generation and model in the OEM registry/catalog; add only observed aliases. Keep product ownership distinct from component identity.
4. Implement proprietary endpoints, layouts and semantics in the vendor adapter through common hooks. Common caps/subjects/transport must not acquire vendor branches. Complete powershelf adapters remain independent per product.
5. Test selection, exact default requests, completeness, overrides and scoped fallback through Runner/CLI. Reuse saved evidence; record uncovered scope separately.
6. Update the single inventory example, support/evidence records and affected documents in the same change. Follow section 7 before pushing.

### Add a transport

Add `transport/<name>.py` exposing a minimal interface (e.g. `get/post`) and
wire it into `Device` in `runtime.build_device`. Raise `errors.TransportError`
uniformly.

## 7. Testing and verification

DGX B300 `nodebios pending` reads `/Bios/SD`, verified on dgx-02.
Manual `--set` checks the model, version and registry and reads back the result.

On 2026-12-23, all 40 DGX B300 nodes staged `PctEnable=Disable` and `ProcessorVmxEnable=Disable` via `--set`. All boot IDs changed. Across 160 CPU-bearing power domains, `intel-speed-select perf-profile info` showed SST-TF and SST-CP disabled and `core-power info` showed CLOS disabled. No OS reported the `vmx` flag. Redfish active and pending both showed Disable on 21 nodes and Enable on 19. Persistence across another boot was not tested.

In a field run of `ibswhc`, all 24 Q3400 switches (16 leaf and 8 spine) reported OK health. Of these, 21 returned historical TmpNG entries.

On 2026-12-22, a single `ibswmon` sample from the same 24 Q3400 switches returned both temperatures, F2B airflow, 28 fan readings and 8 PSU readings per switch.

DGX B300 `nodemacs` queries only host and BMC EthernetInterfaces by default. Preserve virtual and disconnected interfaces. Keep IB, PCIe and BF3 port associations in offline validation only.

### DGX B300 inlet compatibility check

Only for the `hgx/dgx/compute/b300` entry in `_PLATFORM_MODULES`, `tests/test_vendor_layout.py` requires `inlet` after the historical `fan, psu` capabilities in that exact order. `docs/certified-reads.json` must contain one matching verified `dgx_b300_inlet` record (DGXB300, BMC 01.01.44). `nodeinlet` reads `ReadingCelsius` from `TEMP_AMBIENT`. Preserve the historical baseline and the existing checks for all other models.

Before making changes, assess the impact on other models, shared commands and existing users. If other users would be affected, notify the maintainer in advance with the scope, behavior changes and verification plan. If regression testing reveals an impact on another model, promptly report the model, command, reproduction results and recommended action.

### Unit tests

Reuse the project's virtual environment if one is available. Otherwise, create a temporary venv from the repository root, for example on the BCM head node:

```sh
test_venv=$(mktemp -d "${TMPDIR:-/tmp}/nodetools-test.XXXXXX")
python3 -m venv "$test_venv"
. "$test_venv/bin/activate"
```

With the project environment active, install the project and test dependencies from the repository root and run the tests:

```sh
python -m pip install -e . pytest
python -m pytest -q
```

Coverage: hostlist expansion, inventory parsing/precedence/generation,
selectors, output format and `grep -v ,OK` compatibility, ODM registration, the
three sensor subjects against `FakeRedfish`, the info subjects (power/eventlog/
inventory IPMI default, nvsw/ps fixed paths, Dell/Lenovo/SMC/AMI overrides, the
space-after-colon difference), scan cache (write / version-mismatch ignored /
`rung_chassis` hit and fallback), `odm_for` reading the profile (present/absent/
empty odm), `InfoRunner` reporting `BMC unreachable` on a silent transport
failure, `nodelist`/`nodeping` no-arg default-all and reachability checks, and
the per-node deadline (`subprocess` stubbed, no network). Cache tests override
`SCAN_CACHE_DIR` with `tmp_path`.

### Pre-push validation for management command changes

For changes to the CLI, shared dispatch, transports, or OEM adapters, identify
affected commands, backends, roles, and models. Add regression tests through
the actual CLI entry points, then run the full `python -m pytest -q` suite and
`git diff --check`. The existing CI workflow runs these tests.

| Scope | Minimum automated coverage |
| --- | --- |
| Public CLI | Defaults and explicit backends, single-host and batch selectors. Assert per-node output, diagnostics, exit status, and backend requests. A failing or timed-out node must leave other results intact. |
| `nodepower` | Default IPMI and explicit Redfish, single Systems member, host plus auxiliary member, multiple candidates, and explicit `system_id`. Combine mixed layouts and a timeout in one batch. Assert the target and action for writes, and assert that ambiguous targets cause no write. |
| `nodeboot` | Default IPMI and explicit Redfish, one-time boot requests, advertised boot targets, failure reporting, and refusal to write to ambiguous targets. |
| `nodeconsole` | Default IPMI and explicit SSH, open and close dispatch, batch close failures, normal TTY exit and disconnect, and omission of SSH input from logs. |

Run read-only checks with the site inventory for available affected models and
interface layouts. Include representative batch selectors and concurrency
settings. Reproduce reported batch problems with the original command and
options and account for every node. Report retries with increased timeouts or
reduced concurrency separately. Record model, firmware, command, node scope,
success count, and failure reasons. Validate device writes and authenticated
SOL sessions separately on authorized equipment.

Before pushing, report automated, real-device read-only, and real-device
write or interactive results separately. Identify checks limited by hardware
availability, authorization, timeouts, or untested capabilities. Scope hardware
acceptance to the models, firmware, and actions exercised. A BMC SSH handshake
establishes SSH reachability. SOL acceptance requires entering the serial
console and exiting it successfully.

On HGX609 (Supermicro HGX B300), `nodeconsole HGX609 --ssh --console` authenticated and reached ATEN SMASH-CLP 1.05. Running `start /system1/sol1` produced the firmware's serial-session exit instructions, and detaching with `Ctrl-]` returned exit status 0.

On Aivres HGX390 (BMC firmware 2.03 as reported by IPMI), SSH authenticated and detached successfully. The `/smashclp>` shell's built-in help listed no SSH SOL entry. IPMI `sol info` reported SOL enabled. No IPMI serial session was opened during this check.

<a id="live-inventory"></a>

### Real-hardware smoke test (required after an interface change)

Run live checks from the repository root. Confirm the host alias, BMC address and role in the local `inventory.ini` before connecting. Reuse existing settings. If the file is missing, create it with mode `0600` using authorized site values and [inventory.example.ini](../inventory.example.ini) as a guide. Keep the example free of site data.

Run the normal CLI without `-i` so the check exercises default inventory loading. Use `-i` for a user-selected file or isolated test and record the override. Preserve existing site files. Verify Git ignores the local inventory and never stage it. Replace `dl380` with the target compute alias.

```bash
git check-ignore -v inventory.ini
./nodefan dl380
./nodefan dl380 --details
./nodepsu dl380
./nodetemp dl380 --summary
```

**Note**: `nodefan NODE auto` or `nodefan NODE max` really changes device
state; test on a single, known-reversible machine first, never the whole batch.

### Fan telemetry

Choose the `nodefan` display unit during model onboarding. RPM is the default. Declare `fan_display_unit = "%"` only for models verified to expose only PWM or percentage. Missing RPM stays NA or an explicit error even when PWM is present. Never convert PWM or percentages to RPM. `nodefan NODE --details` lists all channels including PWM as ID, name, value, unit and health. Keep zero and missing RPM readings distinct. Health checks, summaries and JSON retain all channels.

### Hardware validation for fan speed control

When adding or changing fan speed control, test the actual CLI on an authorized
representative node for each affected OEM and model. Record the model, BMC
firmware, and fans tested. Unit tests and `--dry-run` verify command selection.
Hardware validation includes the following steps.

1. Run `nodefan check` to record baseline RPM and health. Record the current
   control mode if the BMC reports it.
2. Run `nodefan <node> max` and record the result. Let the fans settle, then
   read the same fans again. Verify the RPM or the BMC's reported target PWM
   against the expected maximum setting.
3. Run `nodefan <node> auto` and read the fans again. Verify automatic mode
   when it is exposed, and check RPM and health. Finish in the mode specified
   by the restoration plan. Attempt and verify restoration even if the
   maximum-speed command only ran partially.
4. Record the CLI result, BMC response, speed readback, and restoration outcome
   separately. Mark the test as passed once the write succeeded, the expected
   behavior was observed, and restoration was verified. If recovery required
   a direct BMC call, record the recovery and mark the CLI operation as failed.
   Mark cases without a representative node as pending hardware validation.

### RemoteMedia hardware validation

For mount failures or retained URLs, follow the [media network guide](VIRTUAL-MEDIA-NETWORK.en.md): tasks, observed source, NAT and reply routes first. Diagnose is a shared read-only action reusing adapter status; HTTP/network logic contains no OEM branches. DiagnosticReport preserves partial checks with nonzero failures without changing mount preparation or controls.

After adding or changing a virtual media adapter, test a mount and eject on
representative hardware for each model, BMC firmware version, and share protocol.

1. Run `nodevm HOST status` and record the initial slot states. Use an empty slot
   and a small test ISO.
2. Run `nodevm HOST mount URL`. Pass `--vm-user` and `--vm-password` if the share
   requires authentication. Run `status` again and confirm the selected slot
   reports `inserted=True` and identifies the test ISO.
3. Run `nodevm HOST eject URL`. If the adapter only supports `nodevm HOST eject`,
   first confirm the test ISO is the only mounted image. Run `status` again and
   confirm the slot reports `inserted=False` and the other slots
   match their initial state.
4. Record the model, BMC firmware, share protocol, slot, and both readbacks.
   Mark cases without representative hardware as pending hardware validation.

#### CIFS test share

On Debian or Ubuntu, install `samba` and `smbclient`. Create a local test
account, set its Samba password with `smbpasswd -a ISO_USER`, and grant it access
to the directory and read access to the ISO. Add this share to the existing
Samba configuration and replace `ISO_USER` with the actual account.

```ini
[share]
    path = /var/www/html/isos/
    read only = yes
    valid users = ISO_USER
```

Place the test ISO in the share. Validate the configuration with `testparm -s`,
reload it, and check authentication and file visibility with
`smbclient //SMB_HOST/share -U ISO_USER -c 'ls'`. Confirm the BMC can reach TCP
port 445 on the Samba server. Wistron GB300 uses `smb://SMB_HOST/share/probe.iso`.
Verify supported protocols for each adapter on its hardware.

### Read-only hardware validation by model

When adding or changing a device interface, track hardware validation by actual
model. For HGX and NVL, select at least one representative of every available
compute model and run each applicable read-only `node*` command. Test separate
generations and models with different management interfaces even within one OEM.
For each NVL model, also run the applicable read-only checks on a representative
of each associated NVSwitch and power-shelf model.

| Device | Read-only coverage |
| --- | --- |
| HGX / NVL compute | `nodeping`, `nodefan`, `nodepsu`, `nodetemp`, `nodeinlet`, `nodemon`, `nodepower status`, `nodeeventlog status`, `nodeinventory`, `nodebootorder`, `nodenetboot list`, `nodemacs` (required), `nodebios status` / `pending`, `nodevm status`, `nodefru`, `nodebmc` / `time`, `nodetask`, `nodefw show` / `status` |
| NVSwitch | `nvswpsu`, `nvswtemp`, `nvswpower status`, `nvsweventlog status`, `nvswinventory` |
| Power shelf | `psfan`, `pspsu`, `pstemp`, `pspower status`, `pseventlog status`, `psinventory` |

Include any other read-only entry points affected by the change. With `nodetask`,
list tasks first and query details with an ID returned by the BMC when one is
available. Use `nodenetboot list` for PXE entries and `nodebootorder` for the full order.
Keep power control, log clearing, BIOS and boot changes, virtual media changes,
BMC resets, clock writes, and firmware updates outside this read-only pass.

Record the platform, OEM, actual model, BMC or NVOS version, representative
node, commands, and results. Check key fields against the device interface.
Distinguish passes, failures, unsupported operations, and unavailable hardware.
Mark cases without hardware as pending real-hardware validation.

#### HGX read-only hardware results

[Historical hardware record](HARDWARE-VALIDATION.en.md#hgx-read-only-hardware-results).

#### MAC snapshot collection and acceptance

Use the capture date for the new filename and add a revision for same-day updates. Include the previous filename, commit, SHA256 and full previous_capture chain in the model manifest. Update references and checksums. For each new compute snapshot, check OEM fields and record order in tests/test_nodemacs_legacy.py or document the limited scope of a targeted sample. Run these checks before committing.

    python -m pytest -q tests/test_hardware_material_layout.py tests/test_nodemacs_legacy.py tests/test_collection_integrity.py

The deliverable is a reproducible NIC–port–MAC–physical-location mapping. Identify the resources required by the model implementation, reuse matching snapshots and follow only relevant links. Completeness is defined by required fields and associations, not a whole-tree crawl.

| Evidence | Required contents | Purpose |
| --- | --- | --- |
| Identity and layout | Vendor, model, role, BIOS/BMC versions and selected System/Manager/Chassis IDs | Establish sample scope while retaining reported identity |
| Host EthernetInterfaces | Complete collections, pages and member bodies; ID, name, description, current/permanent MAC, UEFI path, reported link/speed and related links | Retain physical, virtual and disconnected interfaces |
| NetworkAdapters | Relevant adapter members, model, manufacturer, part number, location, Ports/NetworkPorts, functions, controllers and PCIe links | Establish the actual NIC inventory and BF3/CX card count |
| Ports/NetworkPorts | Collections, pages and member bodies; port IDs, all addresses, link/speed and port/function associations | Preserve each port regardless of Up/Down state |
| NetworkDeviceFunctions | Function members, current/permanent Ethernet MAC, physical assignments and PCIeFunction links | Resolve address sources and physical-card associations |
| Related PCIe devices/functions and location | Model, slot, ServiceLabel, available segment/domain, bus, device, function, BDF and links | Associate each address with its NIC, slot and PCI location |
| BootOptions and active order | Every ID/reference, DisplayName, Description and full UefiDevicePath, plus active BootOrder | Preserve legacy GB200 boot-reference/MAC/PCI-path information and cross-check nodebootorder |
| Manager EthernetInterfaces | Complete collections, pages and member bodies; ID, name, current/permanent MAC and reported supporting fields | Retain default legacy BMC records and distinguish management/hostusb/hmcusb interfaces |
| Model topology evidence | Actual BF3 count, per-card ports, MAC/PCI mappings and vendor or prior hardware evidence | Identify north/south NICs with an explicit basis |

Choose fields and links from actual firmware responses. A member link is not a member body. When model, MAC and PCI location are reported separately, retain the evidence connecting them. Check the actual BF3 count on GB200/GB300, including one- and two-card configurations; do not hard-code counts or retain only boot identifiers.

For new models and migrations:

1. Build a port map: resource ID → card model/identity → port → MAC → slot/PCI → output row. Distinguish host, manager, virtual and boot-option sources, checking every port of each card.
2. Compare the validated legacy script's actual output expressions. Legacy GB200 OS records include boot reference, MAC and PCI/UEFI path; BMC records include interface ID and MAC. Preserve those fields. Each OEM owns additional vendor fields and formatting.
3. Run default nodemacs and relevant nodebootorder queries through the real Runner/CLI against the snapshot. Compare every row, field and its order. Returning MACs alone does not pass when NIC identity or location is missing. Unresolved BF3-to-port/PCI relationships remain explicit association gaps.
4. Cover Down, zero, null, multiple addresses, complete pages and physical/management/virtual interfaces. Preserve records and values without applying PXE eligibility or deduplication rules.
5. Sanitization preserves JSON types, resource links, PCI/UEFI structure and cross-resource relationships. Use consistent address replacements in structured fields and boot text. Never replace UefiDevicePath with DisplayName or delete locating fields for sanitization. Repeat the same regressions after sanitization.
6. Record covered ports, response evidence and specific gaps in the model manifest: URI, field, card/port association and affected command. Distinguish not collected from confirmed not exposed. Budget exhaustion, a saved file or partial replay success does not establish completeness.
7. Declare MAC-scope acceptance only after required fields and mappings are checked. Preserve useful evidence and output when gaps remain, identifying unfinished work. When hardware returns, collect only the missing URIs instead of repeating a fleet audit.

This checklist is scoped to the MAC/boot evidence needed for the task. Other BIOS, sensor, event or firmware resources follow their own task scope.

#### Compute tray MAC acceptance

SMC GB300 reads expanded BootOptions and Manager EthernetInterfaces. Preserve both CSV layouts, manager_id overrides, member order and the full UEFI path. Compare permanent MACs when checking OS evidence. Mask compact PXE name suffixes consistently with MAC() and colon-separated forms. Keep physical mappings in the model manifest. Never infer them from boot IDs or row order.

Verify each compute model, generation and BMC firmware under [CAP-MAC](BMC-ADAPTATION-STANDARD.en.md#CAP-MAC). For a new model, inspect the actual NIC/port list first. Keep MAC, interface identity and available model, slot, BDF, link and speed fields in its OEM implementation; formats may differ by vendor. Compare actual CLI output row by row, field by field and in order against raw responses or validated legacy output, retaining default management records and Down ports. Record evidence, missing resources and unverified scope. Only BMC access is needed; verification may precede OS deployment.

```bash
./nodemacs 'HGX[390,654]'
```

| B300 model | Verified BMC firmware | Default MAC records / GETs | `nodemon` GETs |
| --- | --- | ---: | ---: |
| Supermicro SYS-822GS-NB3RT | 01.07.04.00, 01.12.02.03, 01.12.05.00 | 9 / 11 | 3 |
| Aivres/KAYTUS KR9288-X3-A0-F0-01 | 2.03.ee, 2.03.ef | 18 / 31 | 1 |
| Dell PowerEdge XE9780 | 1.30.60.52 | 4 / 1 | 4 |

Supermicro reads system EthernetInterfaces. Aivres/KAYTUS reads ports and
device functions from chassis NetworkAdapters. See `certified-reads.json` for
per-firmware request sequences, row counts and sanitized fixtures. Use the system vendor, `platform=hgx` and `gpu=b300` for these three models. See `inventory.example.ini`. Dell identifies two dual-port cards in any slots by interface ID. Cross-check each interface and MAC for other layouts, retaining device values and order. Follow all SEL pages. Submit BIOS and PSU changes once, check asynchronous tasks and read back the target values.

The BCM inventory contains 254 confirmed nodes. Fan and PSU completeness
checks each passed on 253 nodes. HGX169 reported Absent for all six fan
readings and the HGX613 BMC reported only five PSUs. Both repeated on isolated
retests and remain incomplete for their respective capability.

#### HGX direct-read coverage

[Historical hardware record](HARDWARE-VALIDATION.en.md#hgx-direct-read-coverage).

### Archive Redfish evidence during direct-read acceptance

For each vendor, platform, generation, role, model and firmware, keep one standard
capture per confirmed normal layout. Select a healthy, responsive device with
complete resources. Add a layout only for verified hardware or interface differences.
Before replacement, compare endpoint coverage, request counts and readings, then
verify redaction, checksums and offline replay. Simulate missing resources in memory.
Use Git history to retrieve older captures.

Reuse the same direct-read layout for the same OEM, model, generation, and role.
A firmware revision alone does not change runtime routing. Verify the established
request and reading contract on each tested revision. Add a layout or firmware
condition only where hardware shows a difference in resources or readings.

Run this on the acceptance host for each new or revalidated fixed-read contract. Keep OEM,
role, platform, generation, actual BMC-reported model and BMC firmware version as separate
identity fields. Add a layout ID when variants differ. Reuse collectors where layouts match
and retain device evidence for each combination. Capture again when identity, firmware,
generation, or layout changes.

Use `<oem>-<platform>-<generation>-<model>-bmc-<version>-<yyyymmdd>.redfish.json.gz`.
Add a role for non-compute devices and a layout suffix where needed. A private manifest
records the exact identity, source node, timestamp, nodetools revision, coverage, and SHA-256.
Keep raw captures, manifests with site identifiers, site inventories, and credentials
in restricted storage.

For each model, generation, firmware, and layout combination that passes hardware
acceptance, commit and push the reviewed, redacted `*.redfish.json.gz` archive to GitHub
with the acceptance changes. Store it in `docs/hardware/<vendor>/<generic|hgx|nvl>/<model>/[<role>/]redfish-archives/`.
The schema-2 `MANIFEST.json` indexes OEM, role, model, firmware and model-manifest
paths. Store detailed evidence in `manifests/<role>/<model>.json`, grouping
firmware revisions of the same model. `samples[].file` is relative to the
own redfish-archives directory. `SHA256SUMS` covers the index, all model manifests
and archives. Update all three when adding evidence; see the
[archive layout](hardware/README.md). Before pushing, review the archive for site
identifiers and credentials, verify the checksum, and run the associated offline replays.
See the [HGX B300 archive manifest](hardware/MANIFEST.json) for an example.

Prioritize exact normal GET paths (including query parameters) with `redfish dump --path`.
Verify HTTP status, body and pagination. Supplement incomplete crawls with targeted reads,
and record unvisited, non-2xx, timed-out and intentionally excluded resources separately.
The dump excludes account/session resources, TaskService, and event entries. Keep separate
restricted evidence if needed. Preserve zero values, empty collections, missing fields and
alarms. Compress with gzip, verify the checksum, decompress and smoke-test replay. Use small
reviewable redacted fixtures for precise requests, missing-page and fallback tests through the
production runner. For sensor acceptance use `redfish replay --expect-rows` and repeat
`--expect-path` in observed order. This runs production routing with offline transports.
Count, ordered GET or HTTP failures return nonzero. Replay can read `.json.gz` directly.
Take expectations from live evidence for the same model, generation and firmware.
`nodemon` replays a single temperature and power sample. When the archive lacks
`system_model`, pass `--system-model` with the model verified for that firmware
to select its direct-read adapter.

As of 2026-12-16, all six SMC/KAYTUS HGX B300 firmware/BIOS layouts have 22 applicable read replays plus opt preview. The MAC gaps and missing 2.03.ee/01.12.05.00 captures are closed; see the [hardware record](HARDWARE-VALIDATION.en.md). `replay_gaps`, `missing_archives` and `missing_firmware` describe actual per-model gaps, not a fixed collection backlog. Read evidence does not close device faults, default-budget timeouts, writes or console acceptance.

Trigger capture from the acceptance workflow for verified combinations, and reuse matching
valid archives. Check missing paths before hardware leaves the lab. Mark incomplete evidence.


Example for a verified compute node. Supply the actual contract paths with `--path`, check coverage, and save the manifest.

```bash
umask 077
archive=$(mktemp -d "$HOME/nodetools-redfish.XXXXXXXXXX")
file="$archive/aivres-kaytus-hgx-b300-kr9288-x3-a0-f0-01-bmc-2.03.ef-$(date +%Y%m%d).redfish.json"
./nodetools redfish dump HGX390 -i inventory.ini --workers 2 --seconds 34 \
  --path /redfish/v1/Chassis/1/Thermal --path /redfish/v1/Chassis/1/Power -o "$file"
./nodetools redfish replay "$file" nodepsu --details --expect-rows 8 --expect-path /redfish/v1/Chassis/1/Power
gzip -n -- "$file"
(cd "$archive" && sha256sum -- *.gz > SHA256SUMS && sha256sum -c SHA256SUMS)
```


The root `hardware/MANIFEST.json` uses schema 3 to locate all model/role indexes. Each `redfish-archives/MANIFEST.json` remains schema 2; sample paths and SHA256SUMS are relative to that directory. BIOS profiles live beside Redfish captures for the same model/role. See [hardware layout](hardware/README.md).

## 8. Code style and commit conventions

### CLI simplicity and sensor precision

Add an option only for a concrete user need. When an agreed convention supersedes old behavior, update the implementation, help, documentation and tests together and explain the impact on callers. Do not add flags, wrappers, duplicate implementations or alternate output branches solely for legacy compatibility. Keep vendor differences in adapters and use one interface for equivalent operations.

Use report.sensor_text for default sensor text, detail rows and CSV. Round decimal ties away from zero. Show whole watts, degrees Celsius, RPM and percentages. Show volts and amps with exactly one decimal place. Display missing readings as NA and retain measured zeros. Apply rounding only during rendering. Preserve collected precision in JSON, calculations, threshold comparisons and health checks. Verify shared changes against the final output of all applicable vendor and role snapshots.

### Keep commands concise

- Daily operations must use a few positional arguments and useful defaults. Use `COMMAND NODE(S) [ACTION]`; the default is a read-only query, without requiring an explicit `status`.
- File conversion takes inputs and an optional output directly. Use only `nodetools inventory import HOSTS_LIST PASSWD_FILE [INVENTORY] --oem OEM --platform PLATFORM`, creating or merging `inventory.ini` by default. Do not restore inventory import `-i`, `--apply`, `--from`, a preliminary touch step, or a duplicate init command.
- View a file with `inventory show [INVENTORY]`.
- Normal help emphasizes nodes, actions and common options. Put retry, logging, profile and estimation settings in `--help-full`.
- Before adding a flag, consider defaults, existing options and positional arguments. Do not add an artificial confirmation step to routine file generation. Keep necessary device-write validation.
- Maintain Bash completion with every CLI change: commands, actions, options, files and inventory nodes. Reuse the real parsers; completion must not query devices or expose credentials.
- Start help examples with the shortest runnable command. Update both manuals, templates, completion and actual CLI regressions together.

The audit confirmed default reads for `nodepower NODE`, `nodefan NODE`,
`nodetemp NODE`, `nodebmc NODE` and `nodefw NODE`. Fan profiles, monitor
estimation settings and SOL log/reconnect options belong in full help.
Run `nodetools completion install` once; source the printed file in the current
Bash shell. Future Bash login shells load it through `~/.profile`.


Group common examples by task. Group workflows by vendor and model when protocols, sequencing or recovery differ. Use recognizable hosts such as smc01 and dell01. Share command lines across languages and keep vendor notes in the adapter package. In the examples section, align headings to the left margin. Indent commands and comments by two spaces. Start comments with #. Place general notes after the commands and prerequisites or warnings before the relevant action.

For each new model, compare the accepted Shell workflow, adapter and validation records. Check the default read, protocol, credentials, preview, operation and recovery conditions. Add HELP_EXAMPLES to the vendor package and register it through the OEM entry point. Each group contains a title and ordered rows. Store each command once and supply English and Chinese text as a pair for each note. The common layer renders the groups.

For nodevm, Aivres requires the original NFS URL for eject. Unmount the share after ejecting all images. Compal uses stop if eject fails. On other models stop can disable the entire service. Help tests parse commands offline. Record hardware verification separately.

Help follows introduction, arguments, then one Examples section, as in nodebios.
Put examples in epilog, never description, preserving workflows and notes.
Normal, full and Chinese help keep this order. Merge advanced examples under
the same heading. The public help catalog checks layout, visibility and parsing.


### Consistent command order and debug support

Device commands use PROGRAM NODE(S) [RESOURCE] [ACTION] [ARGS].
Defaults are read-only. Use `nodefw NODE`, `nodefw -x NODE show`,
or `nodeos NODE bmc listuser`. Use node-first help and examples.
Every public command and independently parsed subcommand must support -x/--debug,
propagate it to execution and retain it across nested parsers. Redfish debug includes
reproducible curl requests, exact URIs and HTTP status. Test parser scopes,
help examples and actual stderr; standalone entrypoints are not exempt.

Debug acceptance must enumerate the complete public parser catalog, including
standalone audit modules, switch wrappers and gen_* scripts. A fixed list of
main roots is insufficient. New entries must be discovered and checked.
Exercise actual execution diagnostics, not only flag presence. Debug belongs
on stderr and must preserve JSON/JSONL/CSV output. Audit tools must reuse
commands.context._apply_defaults, inherit inventory request/node budgets and allow explicit
overrides instead of hardcoding short timeouts. BMC credential overrides apply
only to BMC access; resolve NVOS SSH credentials separately. Never print OS
passwords or credential-template contents in diagnostics.

The optional adapter field firmware_page_size controls firmware pagination.
Absent fields retain existing behavior. SMC GB300 NVL reads the full expanded
collection; HGX retains 16-item numeric pages. Expanded reads reject count
mismatches and duplicate members. Firmware contracts exercise firmware_cli.main
with only transport replaced, including published archive replay.
GB NVL / 70.02.02.01 live validation: three GETs, 31 components plus BIOS/BMC,
33 output lines. Reuse the matching archive containing all contract URIs.
Writes and bulk certification remain separate acceptance work.


- Include runnable examples in `--help` for every public command and each subcommand
  with its own arguments. Lead with common reads using defaults and host ranges where
  applicable. Show a preview or precheck for writes that support one. Verify examples
  after changing arguments and report common input errors with command-specific usage.
- Help acceptance is enforced by tests/test_help_examples.py across command trees,
  independent entries and auxiliary scripts. Examples must be visible and accepted
  by the real argument parser; they are parsed without executing device operations.
  New actions with dedicated options require examples in that command's help,
  covering normal reads, preview/precheck and application where relevant.
  Assert action coverage too; checking only the Examples heading is insufficient.
- Standard library + `requests` only; no extra dependencies (keep
  `pip install .` light).
- No incidental comments; keep naming consistent with existing files; put new
  logic in the right layer, not piled into `cli.py`.
- Before committing, run `python -m pytest -q` in the project environment. Attach
  hardware smoke-test results for interface changes.
- Unless the user instructs otherwise, automatically commit each independent change after verification, push it to the current branch's upstream and verify the remote commit ID.
- Review the staged diff and include only the change and its related tests, documentation and evidence. If tests fail or the change affects other models or users, notify the maintainer first with the scope and recommended action. If the push fails, retain the local commit and report the cause.
- Commit messages in English, imperative, explaining "why".
- Author is always `junli-nv <junliz@nvidia.com>` (already in `pyproject.toml`'s
  `authors` and used as the git identity); do not sign with anyone else's
  name/email.
- Real `inventory.ini` / `hosts.list` stay out of version control (already in
  `.gitignore`); never commit passwords.

## 9. Known limitations and TODO

- HGX B200/B300 use `node*` commands. Complete read-only validation by OEM and
  actual model. See the table above for Supermicro and Aivres sensor results.
- Persistent PXE order was verified on the KR9288 with BMC 2.03.ef. Two network
  BBS entries were exchanged and checked in both the pending settings and the
  active BIOS after power-on. Boot group priorities were preserved.
  The KR9288 adapter rejects AUX reseat pending a confirmed model-specific interface.
- Import maps `Switch`, `NVSwitch` and `NVLSwitch` to `nvswitch` on NVL. Hostnames do not determine roles.
- Role commands filter out cross-role selections with an stderr notice;
  `nodelist`/`nodeping` are role-agnostic and cover everything. `nodeping`
  matches the legacy script and uses a single flood probe
  (`ping -M do -f -c 1 -W <t> -w <t>`), requiring the same privileges the legacy
  script did (root), and thus the same momentary burst as the legacy script.
  Hosts without a BMC address are grouped as `No BMC IP found` (per-host under
  `--long`).
- Planned work includes result storage, alerting, and structured output for the remaining commands.
- Four features are outside the development scope and are excluded from the backlog:
  `nodesensors` (Redfish MetricReports telemetry), `nodecable` (SSH cable checks),
  `nodeflapping` (SSH link flap checks), and `nodemon.ipmi` (IPMI monitoring).
- Info subjects' `clear` (log clearing) and `reseat` etc. depend on external
  tools (`onecli`, `racadm`) or return empty bodies in the legacy scripts, so
  their output details are not compared one by one; re-read the legacy script
  before changing them.
- `spxswhc` and `spxswmon` still require hardware verification.
- Check the meaning and units of column 4 against the original Q3400 `nv show platform environment psu` header. The numeric `PSU-Status` values alone do not establish PSU health.

## Adding a firmware update adapter

`nodefw show` and `nodefw status` use the standard Redfish queries in
`subjects/firmware.py`. When adding firmware update support for a vendor, implement the adapter in the
matching platform's OEM directory and register verified system models in
`firmware_cli.ADAPTERS`. The adapter validates hardware, package, version,
component, and power and task state, then reads the submission result.
`check` and `update` share preflight validation. Only `update` writes.

### Paired fan/PSU and bulk acceptance (mandatory)

Fan and PSU queries are cluster-scale operations. Review BOTH capabilities on
every supplied representative model and firmware: fixed endpoints, complete
physical readings, units, zero values, alarms and fallback. One successful
single-node capability is not model acceptance.

Run automated bulk acceptance using the actual selectors and requested
concurrency, including --jobs 200 when requested. Never silently reduce
concurrency or inflate timeouts. Account for every node and expected reading,
requests, failures, elapsed time and process resources. Verify slow-node
isolation, execution budgets after queueing and transport cleanup. Persist
per-node results incrementally. Missing supported readings or failed bulk
acceptance blocks completion. Hardware/BMC absences require real-device
evidence and an explicit unsupported conclusion, not a successful-read label.

### NVSwitch fan scope

No NVSwitch fan command is provided, and routine read audits do not probe fans.
The tested N5500_LD (BMC 88.0002.1962) has empty fan collections and NVOS rejects
the fan query. This is not a successful fan read or a claim about every model.
Keep compute-tray fans and the PSU-module fans actually reported by Lite-On
power shelves. Another NVSwitch model requires independent hardware evidence.

### Shared OS SSH for BMC user management

`nodeos HOSTS bmc COMMAND` reuses the existing NVOS SSH implementation through
transport/ssh.py, adding stdin payload support without changing existing
NVOS telemetry calls. Local-IPMI account operations are shared; SOL is
compute-only. Keep this flow independent of BMC root authentication.
Usage, tests and hardware validation limits: [BMC-USERS.md](BMC-USERS.md).

### 2026-11-28 SMC GB300 archive and bulk checkpoint

[Historical hardware record](HARDWARE-VALIDATION.en.md#2026-11-28-smc-gb300-archive-and-bulk-checkpoint).

### Generic server support and compatibility extensions

Keep conventional models in `oem/vendors/<vendor>/generic/`, independently of HGX/NVL. Select the actual
model and registered generation (`gen10plus` for the sampled DL325).
`inventory platforms` separates registry entries from hardware evidence packaged in
`support-evidence.json`. Synchronize that artifact with certified-reads.json and run
tests/test_support_catalog.py. Group variables preserve model names containing spaces.

HPE reuses fixed sensor sets, FixedManagementReads and PSU parsing. Optional
psu_legacy_power_field and psu_reading_field select output watts; input-watt defaults
remain unchanged for existing adapters. psu_scoped_fallback rejects incomplete verified
sets, and inlet_thermal_id excludes downstream PSU inlets. Real samples and production
Runner regressions cover all new extensions.

The model-specific delete_bmc_user hook runs after local IPMI revocation. iLO permission
booleans remain true at NO ACCESS; final success requires verified account absence.
bmc_user_auto_sol=False keeps HPE SOL validation separate. DELETE is never retried;
an ambiguous response is read back. RemoteDisconnected GETs clear the pool and retry
once within the existing node deadline.

### New model onboarding checklist

For each new model or firmware revalidation, complete the [onboarding checklist](NEW-MODEL-CHECKLIST.en.md). Fan controls, RemoteMedia, BIOS/SPEC CPU, MAC queries and boot-order reads/settings are independent required reviews. Record evidence and gaps; review scope does not authorize writes.

The reusable [blank template](templates/new-model-onboarding.en.md) includes the capability matrix, per-check evidence, restoration and gaps. Template-only work does not create a device-specific report.

DL380 Gen11 reuses iLO parsers with exact model/generation selection and independent
samples. For declared fixed fan sets, `fan_scoped_fallback` revalidates the same
complete resource instead of losing identity/unit checks in loose legacy parsing.
Strict production replay now also accepts VirtualMedia status and boot-order reads;
write replay remains unavailable. Existing models retain their normal request paths
and write-transport contract.

DL380 Gen11 media mount/readback/eject/readback passed independently over HTTP
and HTTPS on iLO 6 v1.80, including host recognition of the test volume.
iLO can place Base.*.Success in an error-shaped HTTP 200 body; accept only
explicit success messages and require state readback. ResetInProgress, mixed
failures and unknown messages remain failures. Never retry a write or replace
occupied media automatically; eject requires the matching image URL.

DL380 Gen11 fan controls retain ETag on ThermalSubsystem and verify all six
physical fans. Cooling-mode changes reset iLO on the sampled firmware, without
rebooting the host. Require 180 seconds remaining before a change; examples
explicitly use --node-timeout 210. ResetInProgress is pending; lost responses
trigger readback with fresh connections within the existing deadline, never
another PATCH. Authorization failure aborts immediately; incomplete or wrong
readings cannot succeed. Actual max/auto/restoration evidence is indexed under
write_validation. Earlier short-budget failures remain failures; physical
cluster scale remains unverified.

### Model entrypoints and RemoteMedia preparation

The notes below retain historical implementation/audit context. Current organization follows the [migration plan](BMC-ADAPTATION-PLAN.en.md).


Each explicitly registered model/generation has its own adapter class with consistent public interfaces. Concrete models must not inherit another concrete model's capabilities. Share vendor protocols, transports and workflows through common bases/helpers; declare model endpoints, layouts, controls and evidence independently. Legacy vendor fallbacks are not model certification.

The shared `nodevm mount/insert` entrypoint calls `vm_prepare(device, options)` before any mount step. A hook is needed because a step list cannot express readiness for vendors without an enable action. AMI checks RMediaStatus and enables only Disabled, then reads back. Lenovo NVL retains task/slot waiting. HPE DL380 checks NetworkProtocol.VirtualMedia.ProtocolEnabled and conditionally PATCHes/readbacks. Dell uses racadm get/set/get. SMC/Wistron require live slots and advertised InsertMedia; Aivres checks VMMService before RemoteMount/Insert. These adapters declare no separate service switch: never guess an AMI/HPE enable endpoint. Unconfirmed readiness stops mounting.

Enabling changes persistent service configuration and leaves it enabled. Status/eject do not enable. Unknown state, failed enable or failed readback blocks insertion; do not retry writes blindly, alter boot settings or reboot the host. Onboarding must test enabled/no-write, disabled/enable, failure blocking and configuration restoration. Other vendors have automated coverage only unless separate real-device evidence is attached.

The audit covered every OEM class and registry: DL325/DL380 are sibling HpeIlo adapters; Kaytus/Aivres, SMC fallback/B300 and Wistron fallback/GB300 share named protocol bases. HPE NVL GB200/GB300 have separate entrypoint classes. DGX B200 and B300 use sibling modules over DgxBlackwell. B200 retains historical unreviewed reads. Only DGXB300 on BMC 01.01.44 has new fan and PSU evidence. An optional psu_read validates slot and Metrics identities together. Returning None delegates to the standard collector. Vendor/role fallbacks such as DeltaPowerShelf and SmcNvl may be protocol parents; they do not certify unknown models.

DGX B300 only. Prefer native PSU Health. If absent, read STATUS_PSU<n> and PWR_PSU<n> in device order after the depth-two expansion of PowerSupplies (25 GETs total, with linked Metrics as fallback). OK means the observed presence code 1 and healthy enabled output telemetry. Preserve Warning and Critical. Inconclusive readings remain Unknown. Do not infer module health from group redundancy.

HPE DL380/iLO 6 v1.80 hardware: switch PATCH returns InterfaceDisabledResetRequired/ResetRequired; the flag alone does not prove activation. SomePendingReset blocks even when true. Mount never resets iLO automatically. A separate test cleanup GracefulRestart confirmed Current, followed by HTTP/HTTPS mount, host NODETOOLS_TEST visibility and eject. Each already-enabled mount uses 10 GET + 1 POST. Original enabled flag restored, both slots empty, host Boot/PowerState preserved. See tests/fixtures/hpe_dl380_vm_readiness.json and the model manifest virtual_media_readiness_validation entry.

[HPE field reference](https://servermanagementportal.ext.hpe.com/docs/redfishservices/ilos/ilo6/ilo6_179/ilo6_manager_resourcedefns179)：`VirtualMedia.ProtocolEnabled`, `Oem.Hpe.ConfigurationSettings`.


### Previously validated GB300 products and role baseline

[NVL validation history / 历史验证范围](NVL-VALIDATION.en.md).


### Define evidence by capability; avoid indiscriminate collection

Collect evidence to support the requested development, diagnosis and reproducible validation. **Complete means complete for the required scope, not traversal of the entire Redfish tree.** Endpoint count, archive size and universal HTTP success are not acceptance criteria.

- **Check existing evidence first.** For a live retest of current code, reuse completed offline validation and matching evidence, then run the relevant read-only commands. Collect only confirmed gaps affecting the requested validation. Do not turn a live retest into a new archival, certification or full-crawl project.

- Before collection, map each capability to required resources/fields and its verification method. Account for actual OEM, model, CPU, BMC/BIOS firmware and layout. Reuse matching evidence and collect only real gaps.
- BIOS configuration needs active/pending values, relevant attribute registries, types/allowed values, and system/CPU identity. Fan, PSU and temperature checks need the resources, queries and pages consumed by production commands. Include dependencies only when their purpose is explicit.
- Do not crawl the entire Redfish tree indiscriminately. Unrelated logs, historical tasks, telemetry, repeated expansions and other subsystems are outside the default scope. Do not repeatedly increase budgets or retry unrelated endpoints. Broad diagnostics require a task-specific reason and stated scope.
- Cover required command URIs, query variants, members, pages and registry links within scope. Explicit --path requirements must not disappear silently. Check relevant collection counts; unrelated collection gaps must not block the task.
- Distinguish exporter omissions from device limitations. Fix missing link/page handling and add regressions. Preserve evidence for unsupported interfaces, firmware errors, permission limits and bounded retry failures; state affected capabilities and unverified conclusions. Delivery with explicit gaps is allowed; do not label it a complete backup or completed acceptance of affected capabilities.
- A saved file, exhausted budget or passing subset of replays does not establish scoped completeness. Record scope, exclusions, missing/failed paths, HTTP status and stop reasons. Bound retries to avoid wasting time, BMC capacity and storage.
- Publish only reusable sanitized evidence, scope manifests, checksums and executable replays. Keep provenance, raw responses and sensitive material restricted. Commit/push evidence with its code, documentation and tests rather than repeatedly leaving avoidable recollection to the user.

## Five-metric nodemon reads

XE9780 uses four GETs under `/redfish/v1/Chassis/` for eight CSV columns. `--psu-policy` adds two GETs for PSU_MODE, PSU_HEALTH and PSU_STATE.

`System.Embedded.1/Sensors/InletTemp`, `System.Embedded.1/Sensors/SystemBoardPwrConsumption`, `HGX_Chassis_0/Sensors/HGX_Chassis_0_TotalGPU_Power_0`, `System.Embedded.1/ThermalSubsystem/Fans?$expand=*($levels=1)`

All vendors use eight CSV columns. After collector or output changes, run the nodemon CLI on every compute snapshot via tests/test_published_redfish_archives.py. Check the header, five rounded values or NA, exit status and stderr. Never filter by layout or existing certifications. Wistron GB300 firmware 01.05.26.0305 uses four GETs for inlet, node power, total GPU power and 16 expanded fans in order. JSON and strict replay retain individual HSC readings.

See `caps/tray_monitor.py`. Match HGX by `oem`, `platform` and `gpu`. Kaytus KR9288 uses ThresholdSensors once. SMC SYS-822GS-NBRT and NB3RT use Thermal and Power. SMC NVL GB300 uses expanded chassis sensors and the HMC TotalGPU sensor. Keep zero RPM and exclude percent. Never change power sources between samples.

SMC B300 GPU power retains its recorded firmware scope. B200 BMC 01.07.07.00 independently reports total GPU watts through HGX_Chassis_0_TotalGPU_Power_0; monitor uses three fixed GETs. Missing or invalid optional readings remain NA. OS board-power readings are separate, non-synchronous evidence; load behavior remains unverified.

For new firmware, compare `./nodemon HOST --json` with existing snapshots. Capture only missing resources and retain their timestamps. At idle and under steady load, compare the aggregate with the sum of all GPU board readings over the same interval. Check units, board count and sampling period.

Maintain sensor paths in `nodetools_runtime/oem/vendors/smc/monitor.py`. Update sanitized samples, request counts, timings and `docs/certified-reads.json`. Record replay and hardware results separately. All five unavailable readings are NA without extra missing-value messages or sample failures. Standard chassis selections retain the five-metric route.

## Maintaining read evidence

Keep one complete snapshot per OEM, role, model, firmware and resource layout. Keep distinct fault states separately. Compare paths and successful responses before replacement. Record the previous Git commit, filename and SHA256 in previous_capture. Preserve resource timestamps. Keep the NVOS sample under the switch role. Record key field results in HARDWARE-VALIDATION.en.md. Use dates as metadata and avoid per-run directories and standalone batch reports.

For a shared read change, run python3 -m pytest -q tests/test_read_audit_replay.py tests/test_published_redfish_archives.py. Enumerate public reads by role across every sample, independently of OEM registrations and certificates. Review offline_reads rows and gaps for each model. These are regression expectations, not certification. Add observed cases to read_audit. Keep monitor_csv expectations for every compute sample. Private logs and tasks stay out of public snapshots. A gap remains open until matching evidence is available.

## Dell PowerEdge XE9780

Replay both BlueField ports and four BIOS PXE pairs. Check current firmware by component class and version, keeping slot counts separate. Test virtual media with an empty drive and a nonbootable image. Verify the image identity before ejecting and recheck both slots. Record host console output and release separately from persistent kernel configuration.

Prefer the host and iDRAC during dual-system discovery and honor explicit resource IDs. The adapter supplies fixed paths and operation budgets. Explicit site or CLI timeouts take precedence. After HTTP 412, reread offset and profile and stop on concurrent changes. Run `tests/test_xe9780_reads.py` for standard snapshot replay, request counts and delayed application.

Keep bf3-status read-only and separate from the bf3 preset. Optional PSU policy reads use an adapter hook to preserve the default monitor request count.

### OEM routing and XE9780 activation

Keep CLI argument validation and the two-pass Plan executor generic. The OEM registry dispatches discovery policy, monitor readers and snapshot paths. KAYTUS and Supermicro own layout and sensor parsing. Shared AMI media readiness and enable operations live in the AMI driver. Verify offline paths with test_tray_monitor, test_direct_read_contract and test_published_redfish_archives after routing changes.

XE9780 uses Deferred plus an ETag for boot priority. Reject mismatched readback even after HTTP 200. Only the separate apply operation schedules BIOS.Setup.1-1 without reset. Reject active jobs, unconfirmed order differences and changes outside the preset values. Job creation and activation are separate evidence.

For KR9288 2.03.ee/ef, read-only nodevm status may read the verified fixed VirtualMedia collection when VMMService is unavailable. Preserve the service warning and unknown insertion as NA; accept only the known missing-slash URI with a matching Id. Mount preparation remains mandatory. See HARDWARE-VALIDATION.en.md (2026-12-16) for SMC detailed-inventory budget limits and scope. Snapshots accept explicit local /redfish/v1/Registries/ and /registries/ paths plus local Location.Uri without extra default root probes.

### SMC HGX B200 fixed reads

`smc/hgx/b200.py` owns the observed SYS-822GS-NBRT layout independently of B300.
`oem=smc platform=hgx gpu=b200` selects host System/Manager/Chassis 1 directly;
GPU inventory uses HGX_Baseboard_0. Host Thermal preserves zero and Absent values.
Detailed inventory reuses complete-collection validation and four dynamic workers
with the site defaults. Listing Chassis enumerates the requested components;
it is not unrelated startup discovery.

Host, BMC maintenance and HGX EventLog use distinct services. MAC output preserves
the six original fields and every interface in device order, appending
model/slot/port/pci/source. Controller PartLocation supplies slots; explicit boot
labels joined by MAC supply B/D/F without inventing a PCI domain. previous_capture
preserves the prior archive filename, commit and SHA256.

B200 firmware show uses its fixed inventory path and pagination (seven GETs). Keep OS PCI/permanent-MAC evidence separate from BMC output. See the [model notes](hardware/smc/hgx/sys-822gs-nbrt/README.en.md) for BIOS/PXE staging restoration, SOL and virtual-media failure boundaries.

### Concrete model module consistency

Under standard v1.7 ARCH-01, audit every registered concrete sibling before adding
or splitting a model. Use b200.py/b300.py or the established models/<model>.py layout.
SMC B200/B300 now live in smc/hgx/b200.py and b300.py and inherit models.SmcRedfish.
Move class ownership, registration and active certification paths one-to-one;
keep no old-class re-exports and transfer no hardware certification.
The check rejects new shared-file models, partial splits and multiple concrete
classes in one independent model module. HPE DL325, DL380 and KAYTUS/Aivres KR9288 use separate product modules. NVL checks cover model and role.
Run `python -m pytest -q tests/test_model_module_layout.py tests/test_vendor_layout.py`,
then the full suite. The check does not rewrite other vendors in the background.

SMC HGX ownership includes behavior: B300 BIOS base staging and BIOS Setup boot
mode live in `smc/hgx/b300.py`; shared `SmcRedfish` no longer branches on B300.
Both models share host/manager MAC enumeration, pagination and the six base fields.
B200 adds its existing associations and output fields through `_mac_inventory`
and `_mac_row`, retaining its log, slot and PCI interpretation.
B300 gains no association queries or extra columns. Review behavior ownership
alongside file layout; an independent file alone does not complete the cleanup.
This migration compares complete MAC output and request sequences against five
existing SMC HGX archives and regresses BIOS staging, idempotence and no-reset
semantics. It adds no hardware or control certification.

The B300 BIOS preset retains the actual-model check; `gpu` is only a routing hint, and a hint alone retains the prior default path. BIOS Setup regressions use the current `gpu=b300` inventory field and verify the one-time Setup mode and readback. Inventory parsing continues to reject the retired `generation` field.

## Stable package boundaries

cli.py dispatches commands. commands/ owns parsing and execution, core/ owns inventory, scheduling, time limits and product identity, audit/ owns read audits and snapshot replay, and support/ owns published support data. Keep vendor behavior in oem/vendors/. Register concrete identities in core/products.py and bind adapters in oem/__init__.py. Preserve historical device evidence.

Start with the [task procedure](templates/procedure.en.md). Update docs/certified-reads.json only for verified hardware scope. Generate the packaged evidence and platform table from the repository root. Build releases from a clean checkout to exclude stale build/lib files.

    python -m nodetools_runtime.support.generate
    python -m nodetools_runtime.support.generate --check
    python -m pytest -q

### Architecture baseline and regression

In a Git checkout, run the following checks. CI discovers them through pytest.

    python -m pytest -q tests/test_architecture_contract.py
    CHECK_WHEEL=1 python -m pytest -q

The fixture tests/fixtures/architecture-ae00fcb.json covers tracked directories, runtime module paths, static layer dependencies, entry points, arguments and inventory parsing. Extend vendor trees, hardware archives and test fixtures in place. Compatible optional arguments are allowed. OEM layout and evidence checks still apply.

Trace a failure to the affected path, import, command or field. Changes to the baseline or rules require maintainer approval. Record rationale, scope, migration and regression results. Update only approved differences. Tests read the fixture without modifying it.

For cross-layer changes, run the full suite and clean wheel checks on Python 3.8 and 3.12 with pip, setuptools and wheel installed. Replay identical snapshots before and after the change. Report differences in exit codes, output and request order, identify gaps and separate hardware verification from offline results.

## Batch log analysis

For new models and output changes, review filters in legacy scripts and comments. Update both language editions with Shell examples for the vendor, role and actual fields. Test missing components, fleet-wide faults, normal variation and collection failures with sanitized logs or snapshots. Document threshold scope. Keep bak vendor-neutral.

[Batch log analysis](LOG-ANALYSIS.en.md)

Write operator guides for a first-time user. Start with symptoms, commands, interpretation and recovery checks. Keep source history and migration decisions in OEM-CROSSWALK.md. Test the documented output using tests/test_field_recipes.py.

### DGX B300 nodevm

DGX B300 virtual media writes are restricted to BMC 01.01.44 and NFS ISO images. The historical registry baseline is unchanged. Only this model has a new write assertion in tests/test_vendor_layout.py. AMI DelayInActionCompletion indicates acceptance only. Wait for initialization and read back service state and the complete slot set. Check tasks and slot state separately for mount and eject. Preserve failures and never automatically resend writes. See tests/test_dgx_b300_vm.py.

### nodeboot IPMI UEFI

Explicit `--mode uefi` or `--mode legacy` takes precedence over detection for `pxe`, `disk` and `cdrom`. Use the standard backend even for Dell virtual media. Verify the requested EFI bit for IPMI and `BootSourceOverrideMode` for Redfish (`Once` and `Continuous`). Reject unsupported modes and readback mismatches. Keep `bios` and `clear` on automatic mode.
In automatic mode, IPMI uses `options=efiboot` for `pxe`, `disk` and `cdrom` only when the node or its OEM adapter identifies UEFI mode. Legacy and unknown modes omit the option. `bios` always uses `chassis bootdev bios` without the EFI flag (`80 18`). After each successful write, `bootparam get 5` verifies validity, one-time scope, boot mode and target. If verification fails, inspect the BMC before rebooting. Confirm the actual boot destination on the console.
Redfish selects `Once` and `BiosSetup` independently of IPMI. Supermicro SYS-822GS-NB3RT also sets `BootSourceOverrideMode` to `Legacy` for this request only. The permanent UEFI configuration stays unchanged.
Keep boot mode detection specific to each node. Ignore shared scan templates. Raise `BootUnconfirmed` on failed readback to prevent a second write via Redfish. Preserve the Dell XE9780 default virtual CD path through iDRAC.

The BIOS setup hook only covered one action. Use ipmi_boot_mode for a model policy covering all four IPMI selectors. Both IPMI paths share ipmi_once. Do not probe Redfish or reuse a shared scan template to infer the current mode. Failed readback must not trigger a second write.
