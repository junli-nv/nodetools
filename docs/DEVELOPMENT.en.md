# Developer guide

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

## 1. Background and goals

Troubleshooting GB200/GB300 used to rely on a pile of shell scripts forked per
OEM (`nodefan.*`, `nodepsu.*`, `nodemon.*`, `pspower.*` …); the same task was a
different file for every ODM, which is expensive to maintain. nodetools folds
them into one **role-prefixed** command family, keeping the legacy naming:

- Command name = prefix + subject: **prefix names the role**, **subject names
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
structure leaves room for more subjects (BMC info, button/reset, IB/SPX
switches, …).

> The tool's own output is always English; only the docs are bilingual.

### Where the interface knowledge comes from

The Redfish endpoints, control commands and sensor names are not guesses; they
come from reading the existing scripts end to end:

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
Role commands resolve via `cli._role_hosts`: when a noderange is named,
resolution happens first and is then filtered by role (cross-role hosts are
skipped with a notice); use `--all`/`--group` to select the whole role group.

## 2. Architecture overview

```
nodetools (launcher)
  └─ nodetools_runtime.cli
       ├─ arguments.py   parse args
       ├─ inventory.py   parse/generate inventory
       ├─ selection.py   selectors → host list
       ├─ reach.py       BMC ICMP reachability (list/ping)
       ├─ scan.py        Redfish endpoint scan + cache (the only cache writer)
       ├─ console.py      nodeconsole: IPMI SOL (legacy port + pty session)
       ├─ runtime.py     parallel engine: build Device, run caps/control (read-only)
       │    ├─ model.py       role/ODM lookup (odm_for) + classify
       │    ├─ caps/*.py      sensor collectors (fallback ladders)
       │    ├─ subjects/*.py  info subjects (power/eventlog/inventory, line output)
       │    ├─ oem/{hgx,nvl}/*.py       ODM differences (extra paths + control + info overrides)
       │    └─ transport/*.py Redfish / IPMI / racadm
       └─ report.py      output formatting (sensor CSV/summary + info lines)
```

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
| `hostlist.py` | hostname range expansion | see §5, unit-tested |
| `inventory.py` | inventory parsing + `hosts.list` generator | syntax in §5 |
| `selection.py` | selector parsing (group/name/pattern) | selects only what you name |
| `reach.py` | BMC ICMP reachability | used by `list`/`ping`; no credentials |
| `scan.py` | probe collection endpoints, record per-chassis capability map + device identity/ODM | **the only cache writer**; others read via `rung_chassis`/`odm_for` |
| `model.py` | `Device`, `classify`, `odm_for` (reads the scan profile's ODM) | `unknown` when uncached; commands never probe |
| `ladder.py` | "try in order, return the first non-empty" | core control flow of collectors |
| `transport/redfish.py` | Redfish `get/get_raw/post/patch` | `verify=False`, 3s connect timeout |
| `transport/ipmi.py` | ipmitool wrapper, `sdr` / `raw` | two password modes, see §5 |
| `transport/racadm.py` | Dell racadm | `available()` returns False when missing |
| `caps/common.py` | Reading construction, health/speed/num, collection/sensor enumeration, `rung_chassis` | shared helpers |
| `caps/{fan,psu,temp}.py` | fallback ladders for the three sensor caps | see §4 |
| `subjects/common.py` | info helpers: `resource`/`entries`/`log_lines`/`column_t`/`jq`/`post`/`patch` | shared line-output helpers |
| `subjects/{power,eventlog,inventory}.py` | handlers for the three info subjects; nvsw dispatches to the ODM `nvswitch_power`, ps uses fixed NVIDIA paths, compute dispatches to ODM | see §4b |
| `subjects/{boot,bootorder,netboot,macs,bios}.py` | handlers for the five boot subjects (compute only), dispatching to `device.odm.<subject>` | see §4c |
| `console.py` | `nodeconsole`: `_argv`/`open_one`/`close_all`/`attach` (IPMI SOL: legacy port + pty session) | see §4d |
| `oem/base.py` | `Oem` base (GBXX reference) + `power`/`nvswitch_power`/`eventlog`/`firmware_inventory`/`boot`/`bootorder`/`macs`/`bios`/`netboot`/`vm` + `_ipmi_raw` | vendors fall back here when an endpoint is absent |
| `oem/{hgx,nvl}/<odm>.py` | per-ODM control actions / extra chassis / info overrides | reading mostly uses the generic ladder |
| `runtime.py` | `build_device` (+ scan profile), parallel `Runner`/`InfoRunner`, `Scanner`, error isolation | per-host try/except |
| `report.py` | sensor lines/summary (field order per subject) + info lines (`format_lines`) | keeps `grep -v ,OK` working |

## 4. Collection ladders (fallback order)

Each capability "tries in turn and returns the first backend that has data",
implemented with `ladder.first`. So even if the ODM is wrong, any working
generic path still yields data.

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
- NVSwitches and power shelves dispatch independently. The base adapter keeps
  the legacy NVIDIA paths. Other devices use Redfish discovery, with
  `system_id`, `manager_id`, or `chassis_id` to scope a shared BMC.
- On Compal NVSwitches, discovery can read power status from `Systems/Self`.
  The legacy `nvswpower.cpl` mapping `reseat=FullPowerCycle` is an NVL interface
  reference. Qualify writes on the actual model before enabling them.
- The `Oem` base class is the **NVIDIA GBXX reference implementation** (legacy
  top-level scripts + `func.sh`):
  - `power`: IPMI `power <action>`, printing `N/A` on failure (matching the
    legacy `|| echo 'N/A'`); `reseat` uses the GBXX auxiliary power cycle
    (`nodereseat`/`func.sh`), while DGX overrides it to `Chassis/BMC`
    `AuxPowerCycleForce`, Aivres to IPMI `raw 0x3c 0x28`, and SMC/Lenovo
    implement their own;
  - `nvswitch_power`: the legacy NVIDIA `Systems/System_0` `ComputerSystem.Reset` supports `on/off/cycle`.
  - `eventlog`: reads
    `HGX_Baseboard_0/LogServices/EventLog/Entries` by default (`[HMC]`), `bmc`
    uses IPMI `sel list` (`[BMC]`), `clear` clears `Systems/system`, the BMC
    SEL/EventLog and the HGX EventLog;
  - `firmware_inventory`: `UpdateService/FirmwareInventory`, line
    `name:Id Version` (**no space** after the colon, matching legacy
    `query_firmware`).
- Each vendor overrides **only where its HGX x86 script differs** (e.g. Dell
  iDRAC Sel, Lenovo `PlatformLog`, SMC `Log1`, AMI/GIGABYTE `Managers/1/SEL`,
  DGX BIOS+HGX), and falls back to `super()` (the GBXX convention) when the
  endpoint is absent.

Before changing an info subject, **re-read the matching legacy script** to
confirm the endpoint, fields and separator (space / comma / tab / `column -t`
alignment); do not guess. `subjects/common.py`'s `column_t` approximates
`column -t`, and `jq`/`jq_out` approximate `jq` (mind the quoting difference
between `jq -r` and `jq`, e.g. the quoted `PowerState` in SMC/NVSwitch).

## 4c. Boot subjects (boot / bootorder / netboot / macs / bios / vm)

Boot subjects **only make sense for compute trays**: `config.INFO_SUBJECTS`
marks `boot/bootorder/netboot/macs/bios/vm` as `("compute",)`, so only `node*`
commands are generated and `nvsw*`/`ps*` produce none. Output rules match the
info subjects (line-oriented, already prefixed with `<node>: `).

- **boot** — `nodeboot` defaults to IPMI `chassis bootdev`. With `--backend redfish`, validate the system and the advertised `Once` override. Internal adapter calls may still use `Oem.boot`. For Supermicro B300, `bios` sets UEFI mode and verifies the one-time override.
- **bootorder** — `Oem.bootorder`: `BootOptions?$expand` for `Id`/`DisplayName`/
  `UefiDevicePath`, then match each entry of `Systems/<id>`'s `Boot/BootOrder`
  (first `grep -w` on the number with the `Boot` prefix stripped, then on the
  whole string). The base class keeps JSON quoting (matching `jq` without
  `-r`); ODMs set `bootorder_quoted=False` / `bootorder_sep=","` /
  `bootorder_expand` to get bare fields.
- **macs** — `Oem.macs`: pick the PXE entries out of the BootOptions
  `UefiDevicePath` and take MAC/bus using the legacy `sed`/`awk` field order
  (note: the legacy pipeline actually treats the **IPv4 field** as macA, so the
  "mac" in the output is only a real MAC when the `UefiDevicePath` lists MAC
  before IPv4); then add the `Managers/<bmc>/EthernetInterfaces` BMC MACs.
- **bios** — `Oem.bios`: `Systems/<id>/Bios` `Attributes` as `key=value` per
  key, grepping out vendor noise keys. `base`/`pending` are write paths only on
  Lenovo/SMC.
- **netboot** — `subjects.netboot` lists PXE entries and joins them to hardware
  discovered by `boot_nics` using valid MACs. `prefer` updates persistent
  priority after batch preflight. Supermicro uses `FixedBootOrder` and
  `UEFINetwork`. NVL uses the advertised settings resource or system
  `BootOrder`. Check for changed order before writing and verify it afterward.
  Legacy `pxe` uses the OEM action.
- **vm** — `Oem.vm(device, action, options)`: virtual media (**a write**). The
  base class is NVIDIA/AMI: it discovers the non-`HGX` `BMC_ID` and the first
  `CD*`/`USB*` interface, `enable` goes through `AMIVirtualMedia.EnableRMedia`,
  and `mount`/`eject` through `VirtualMedia.InsertMedia`/`EjectMedia`;
  Compal/Netweb/Aivres/SMC/Dell override their endpoints and action sets (Dell
  goes through `racadm remoteimage`). `options.image`/`vm_user`/`vm_password`
  come from `nodevm`'s positional `image` plus `--vm-user`/`--vm-password`
  (`arguments._add_info_opts` extends the `vm` subject).

> Known deviations from the legacy scripts:
> - SMC `nodenetboot` and `nodebios base` had **no** `<node>: ` prefix; the
>   framework prefixes every line;
> - Lenovo `nodebios base` pretty-prints with `json.dumps(indent=2)`,
>   approximating `jq`'s formatting;
> - `nodevm`'s AMI `EnableRMedia` carries an `If-None-Match: not_match` header in
>   the legacy script, which the current transport cannot send (custom headers
>   are unsupported); Aivres `media`/`insert`/`eject` raw responses use compact
>   JSON instead of the legacy script's verbatim curl body.

> `nodebootorder`/`nodemacs`/`nodebios`/`nodevm status` are read-only;
> `nodenetboot prefer`/`pxe`, `nodebios base` and `nodevm`'s
> `enable`/`mount`/`insert`/`eject`/`umount`/`stop` **modify** the BMC/BIOS.

## 4d. Console (nodeconsole)

`nodeconsole --ssh` opens the BMC serial endpoint with OpenSSH using the same single-node and PTY session rules.

`nodeconsole` is not part of `SENSOR_COMMANDS`/`INFO_COMMANDS`; it is a dedicated
subcommand in `arguments`, handled directly by `cli._cmd_console` (dispatched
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

Normative requirements live in the [BMC adaptation standard v1.3](BMC-ADAPTATION-STANDARD.en.md) for new models, existing cleanup, shared optimizations and firmware review. Use the [checklist](NEW-MODEL-CHECKLIST.en.md) and [blank template](templates/new-model-onboarding.en.md) by clause. Separate implementation, automated, read/control hardware and physical bulk acceptance. Default inspection is read-only; power defaults to state queries only. Keep implementation details here and in code rather than duplicating gates.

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

Future additions, remediation and refactoring must use `vendors/<vendor>/generic|hgx|nvl`:
- `generic` contains ordinary server models; `hgx` contains confirmed HGX products, not every GPU server.
- `nvl` uses concrete models such as `gb200` and `gb300`, each accounting for `compute_tray`, `nvswitch_tray` and `powershelf`. Create executable entries only for implemented roles; record gaps without empty implementations or invented support.
- Each concrete model has an independent registration and implementation entrypoint. CPU, memory and card differences do not split models. Share protocols/workflows without concrete-model inheritance.
- Delta, Flex, LiteOn and Megmeet are powershelf component suppliers within existing scope. Their shared mechanisms belong to the protocol layer; product-owned powershelf entrypoints belong under the system vendor NVL model. Register generations/models only from confirmed information, not all as GB300.
- An NVL system vendor may reference an evidenced component implementation through its powershelf entrypoint. Record product ownership, actual component supplier and BMC stack separately. Do not infer switch/power suppliers from compute vendors or invent assembly bindings. Shared workflows may remain generation-neutral without certifying a particular model.
- Remove old top-level `oem/generic`, `oem/hgx` and `oem/nvl` trees, updating internal imports, tests and active evidence indexes. Keep no directory shells, virtual namespaces or fabricated class module identities. The new standard takes priority. Keep existing usage only where it adds no burden; migrate conflicting interfaces and tests explicitly rather than adding compatibility scaffolding.
- Map active evidence class identifiers one-to-one without expanding certification or legacy exceptions. Preserve raw archives and evidence scope.
- Do not independently rename categories to `server`/`gpu` or change agreed categories, names, hierarchy or support boundaries. Explain reasons, impact and migration, discuss with the user and obtain explicit agreement before such changes. Already-authorized work within these agreements needs no repeated approval.

Directories express code organization, not actual resources, product ownership or capability evidence. Unimplemented categories need no empty directories.

### Shared framework and vendor adapters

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
  and external behavior. Prefer backward-compatible extensions. For an unavoidable
  breaking change, document the migration path. Test the target model, add or run
  regression tests for affected existing implementations, and validate representative
  hardware as described in section 7. Record cases where hardware is unavailable.
  Results from one vendor apply to the models tested for that vendor.

### inventory syntax and precedence

```
[compute]
vdc1-pro2-t10-gpu-cp-01 host=10.128.235.129
[compute:vars]
bmc_user=root
bmc_password=0penBmc
[all:vars]
timeout=5
[nodehealth:defaults]
jobs=18
timeout=10
node_timeout=30
```

- **Comments**: whole-line `# ...` / `; ...` and inline `# ...` are ignored
  (everything after `#` is a comment).
- Address keys: `host=` / `bmc_ip=` / `ansible_host=` / `ip=`, or the second
  bare token.
- Variable precedence: `[all:vars]` < group `:vars` < inline `key=value`.
- Role comes from the group (`compute/nvswitch/powershelf`), with a name-pattern
  fallback.
- Role credential fields: compute `bmc_*`, nvswitch `nvswitch_bmc_*`,
  powershelf `powershelf_bmc_*` (falling back to `bmc_*`).
- `[nodehealth:defaults]` provides jobs/timeout/node_timeout/summary defaults,
  active when not passed explicitly.
- `node_timeout` is the **whole-node wall-clock budget** (seconds, default 30):
  once spent, Redfish/IPMI makes no new request and in-flight requests are
  clamped to the remainder, so a slow BMC cannot stall the batch. It applies to
  capability commands only; `scan` leaves it unset (it is a long task by
  design), and there is **no CLI flag**.
- The `hosts.list` generator groups by `DeviceType`: `PhysicalNode→compute`,
  `PowerShelf→powershelf`, `Switch` whose name contains `-gpu-nvl-` → `nvswitch`,
  otherwise `switch`.

Compute Redfish and IPMI credentials can be configured independently:

```ini
[compute:vars]
bmc_username=redfish-user
bmc_password=CHANGE_ME_REDFISH
ipmi_bmc_username=ipmi-user
ipmi_bmc_password=CHANGE_ME_IPMI
```

`bmc_user` remains an alias for `bmc_username`; when both occur in the same
precedence layer, `bmc_user` wins. Only absent IPMI fields inherit BMC values;
explicit empty values are retained. `--user` and `--password` override the
corresponding field for both protocols. NVSwitch, power-shelf and OS credentials
remain role-specific. Importing `passwd.sh` preserves independent IPMI fields.
Inventory files use INI content regardless of extension; pass `-i inventory.txt`
for that filename. The default filename remains `inventory.ini`.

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
The role is decided by the **command prefix** (`node*`/`nvsw*`/`ps*`); compute /
nvswitch / powershelf **each have independent psu/temp/fan sensors** that must
not be mixed, hence:

- no noderange → the whole role group;
- with a noderange → resolve first, then filter by role (cross-role hosts are
  skipped with an stderr notice);
- `nodelist`/`nodeping` are role-agnostic and cover the whole inventory.

```sh
reachable=$(./nodeping --long vdc1-pro2-t10-gpu-cp-[01-18] \
            | awk -F: '/pingable/{print $1}' | paste -sd, -)
./nodetemp "$reachable" --errors-only
```

### Platform, OEM, role and cache

`runtime.build_device` reads identity from the BMC service root and first Manager and System. `model.platform_for` distinguishes HGX (B200/B300) from NVL (GB200/GB300), while `model.odm_for` identifies the OEM independently. The inventory supplies the role through an explicit `role=` or a built-in role group. `oem.for_device` selects an adapter using platform and OEM, so different NVL OEMs can use different adapters. Inventory entries can override detection with `platform=` and `oem=`.

When an OEM spans multiple platforms, register a specific adapter by `(platform, oem, role, generation)` in `oem/__init__.py`. Dell NVL compute nodes use `oem/vendors/dell/nvl/common.py` for Redfish virtual media status. Enable writes after validating the firmware workflow. Use `None` for an adapter shared across generations. Review the [NVIDIA RMS hardware list](https://docs.nvidia.com/rms/documentation/reference/hardware-compatibility-list/) for device identities and interfaces. Qualify each write against the specific device and firmware before registering it.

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
KAYTUS keep separate OEM identities. Use `platform=`, `oem=`, `generation=`,
and `system_id=` where needed. Hardware validation is pending for the new
paths. Verify writes separately per section 7.

### Wistron GB300 NVL hardware interfaces

The Wistron `GB300 Bianca PDB` (BMC `01.05.26.0305`) exposes its host as
`Systems/system`, managed by `Managers/BMC_0`. The separate
`Systems/HGX_Baseboard_0` exposes the GPU resources and is managed by
`Managers/HGX_BMC_0`. Firmware can repeat a module serial across several GPUs.
In that case, `nodeinventory --gpu` reports the per-GPU serial as unavailable
and displays the GPU UUID.

Hardware checks passed for `nodebmc info/time`, `nodefw show`, `nodemon`, and
`psfan` on the paired Delta Power Shelf. `nodemon` reads total tray power and
both PDB HSC power readings. `nodebios --set` was verified to stage a value and
restore the original. This firmware lacks the fields required by the `base`
and `bf3` presets. The PXE check used `nodenetboot prefer --mac` to promote one
port, read back the full `BootOrder`, and restore the original order. The
existing boot override retained its original value.

#### Wistron GB300 default direct reads

Set platform=nvl, oem=wistron and generation=gb300 for the compute tray. The default host system is Systems/system. An explicit system_id takes precedence. MAC collection uses one GET for seven IPv4 PXE records and falls back to the plain BootOptions collection on the same system if expansion is unavailable.

Verified normal request counts and rows are 1/16 for Wistron fans, 2/2 for HSC input power, 1/1 for inlet, and 4/4 for monitoring. The Delta 3.1.6 shelf uses 1/12 for fans and 13/6 for PSUs. NVIDIA N5500_LD 88.0002.1961 uses one NVOS query each for HSC power and temperature. Wistron nodepsu --details retains the extended HSC telemetry.

| Device | Additional direct read | GETs | Output |
| --- | --- | ---: | --- |
| Wistron GB300 | `nodetemp` | 10 | 57 points, including four SSD values reported as null |
| Wistron GB300 | `nodeinventory --details` | 45 | Two system and 43 chassis identities in 22.7 seconds |
| Wistron GB300 | `nodeeventlog bmc` | 1 | The BMC returned an empty event collection |
| Delta NVIDIA_PMC | `pstemp` / `pspower` / `pseventlog` / `psinventory` | 1 / 1 / 3 / 1 | 33 temperatures, one power state, five events and four firmware rows |

Hardware inventory reads the full chassis link list and fetches identities over four connections with a shared deadline. Paged chassis expansion omitted members on hardware. Layout selection uses platform, OEM, role and generation.

An exclusive Slurm allocation verified max and auto fan control on one idle tray. All 16 rotors reported OK. Ranges were 13,845–25,869 RPM initially, 28,912–33,897 RPM at max, and 13,845–23,976 RPM after restoring auto.

The single-rack audit covered 18 compute trays, eight shelves and nine NVSwitch trays. After retries, 846 of 1,008 Wistron trays passed both fan and HSC checks. The same 162 BMCs in racks n03–n10 and p08 timed out during connection.

The [GB300 NVL archive manifest](redfish-archives/nvl/gb300/MANIFEST.json) records partial captures and targeted additions. Event contents stay in private acceptance records.

### HGX B300 hardware interfaces

Supermicro `SYS-822GS-NB3RT` (BMC `01.12.02.03`) uses `Chassis/1` for host PSUs.
The GPU baseboard separately exposes HSC/HSCC resources. `nodepsu` merges
modern and legacy host PSU records by serial. Aivres/KAYTUS
`KR9288-X3-A0-F0-01` (BMC `2.03.ef`) uses `Systems/1` and
`Managers/1/VMMService`. `Systems/NV` provides GPU serials.
BIOS staging, PXE settings, and fan modes were exercised on both models.
Supermicro writes to `Bios/SD`. On the SYS-822GS-NB3RT, `base` distinguishes staged and active settings. Allow time for firmware synchronization, power-cycle separately, then check active settings. [Supermicro FAQ 40119](https://www.supermicro.com/en/support/faqs/faq.php?faq=40119)

The KR9288 requires the parent `Bios` ETag
when writing `Bios/Settings`. Supermicro `stop URL` detaches the slot matching
the exact URL. Firmware may retain the configured URL after detaching.
Mount waits for the Redfish task and checks `Inserted`. On hardware, KR9288 mounted and ejected an NFS ISO and restored its original mount. Supermicro inserted and ejected an ISO served by Apache on standard HTTP.
On the KR9288, `nodenetboot prefer` stages `NetworkBbsPriority` in `Bios/Settings` using the parent `Bios` ETag. `status` reads back the pending order. This changes the order within the network group and preserves the relative order of the disk and network groups.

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

Use the identity reported by the PMC, or set `oem=liteon`, `oem=delta`,
`oem=megmeet`, or `oem=flex` in inventory. Lite-On and Delta each have a
dedicated adapter. Megmeet and Flex use standard discovery through
`oem/protocols/megmeet.py` and `oem/protocols/flex.py`. Unidentified vendors use the generic
adapter. Fields and capabilities depend on the device response. Older shelves that report only NVIDIA/DGX or no known OEM retain
the existing read-only Delta PSU sensor fallback.

For a new PMC, verify standard Redfish resources first. Register a
platform/generation or OEM/role adapter in `oem/__init__.py` when needed,
and register specialized PSU readers in the OEM fallback table. Record the
PMC model, firmware, and resources, and preserve the `ps*` command contract.
Qualify writes separately. Delta's inventory fallback follows public
documentation. Delta, Megmeet, and Flex are pending site hardware validation.

[NVIDIA PowerShelf vendors and models](https://docs.nvidia.com/multi-node-nvlink-systems/nvfupd-guide/examples/powershelf.html)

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
| Logs and tasks | `*eventlog`, `nodetask`, `*inventory --tasks` | Clear on supported adapters. Task cancellation and diagnostic bundles remain open |
| Power and console | `*power` state, `nodeconsole` SOL | Qualify main power, AUX power, and BMC restart separately, including rack devices |
| Additional legacy tools | Health monitoring, NVLink/UPHY, chassis and platform sensors | Compare thresholds, telemetry schedules, and alarms per tool |
| Management plane | `nodebmc` identity, firmware, and clock | Qualify `reset` and `time --set` per model. Extend account and network settings per model |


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
   vendor, platform, generation, and role in inventory. Keep fixed interfaces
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
`platform`, `oem`, and `generation` values in the inventory template. When
resources vary by device, discover only the collections the command needs.
Record request counts and test fallback and output completeness before merging.

Lenovo GB300 `nodefan` is an implemented read-only example. With `platform=nvl`,
`oem=lenovo`, and `generation=gb300` in inventory, the adapter uses
`inventory_fixed_caps` to skip startup discovery for `fan` and sends one GET
to `/redfish/v1/Chassis/<chassis_id>/Thermal`. The default is `Chassis_0`.
One response supplies all eight PWM and sixteen RPM readings.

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
  These are not rack AC PSU modules. Separately verified fan/temp/inlet/monitor reads use 1/9/1/4 GETs and return 24/50/1/4 rows. Writes remain unverified.
- Lite-On PF-1333-7RB and PF-1333-9RB, PMC CM-14MP-1RB / `r1.3.9`:
  retain separate hardware evidence while reusing the verified layout.
  With `platform=nvl`, `oem=liteon`, `generation=gb300`, fan and default PSU
  reads each use one GET for six rows; PSU `--details` uses eight GETs.
  Temperature uses one GET for 21 rows. Merge detailed identity and legacy
  `Power` watts by serial rather than reading value.

The optional shared extension `psu_read_sensors` expresses a fixed list of sensor
GETs. Existing `psu_sensor_chassis` bulk collection reads cannot express the
two-request SMC path. Adapters without the new field retain their existing
collection ladder and CLI. The SMC fixed reader is registered only for
`nvl/smc/compute/gb300`; GB200 and unknown generations keep discovery.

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
- **Share policy and execution logic; do not require different vendors or CPUs
  to use identical BIOS field names or values.** OEM adapters retain targets,
  field/value mappings, resource paths and justified firmware differences.
- Reuse shared CPU/target identification, field discovery, completeness and type
  checks, registry writability/allowed-value validation, preview, idempotence,
  staging, error handling and complete target readback. Do not copy entire
  workflows for new OEMs. Consolidate existing variants through explicit,
  tested extension points.
- Preserve `nodebios NODE opt --dry-run` and `nodebios NODE opt`. Preview never
  writes. Missing controls, unsupported values or ambiguous identity reject the
  entire profile. Missing required metadata must fail; never guess enum IDs.
- Preserve real ETag, settings-path and display-value/numeric-ID differences.
  Shared code must not remove required vendor checks. Regression-test existing
  OEM request, output and failure semantics when changing shared behavior.
- Keep one NUMA domain per CPU socket and disable CPU virtualization:
  Intel SNC/VMX disabled; AMD NPS1/SVM disabled, with extra NUMA splitting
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
  permitted values before staging, then read back every target value. Missing or
  unsupported values must fail explicitly, never produce a partial preset.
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
PowerPerformanceTuning=OS Controls EPB; LatencyOptimizedMode=Enabled;
LLCDeadLineAlloc=Disabled; KTIPrefetch=Enabled; StaleAtoS=Disabled.
Do not alter C-states, SMT, memory clocks or MMIO. Base retains its two controls.
SMC HGX now selects this Intel profile by capability rather than model name.
All eight string attributes must exist and the firmware registry must permit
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
SMC NVL remains unsupported. Generic compatibility does not
certify additional models; each needs hardware evidence. Manual --set remains
independent. HGX125 (B200, BIOS 1.5)
passed real opt staging and all eight active-value checks after power cycling.
NUMA changed from 4 to 2; all eight B200 GPUs and Slurm registration were
verified. DRAIN remains set. B300 real opt and GPU performance remain untested.
See bios-profiles/smc/ for the sanitized evidence.

Reference: SMC SYS-112H-TN / X14SBH, one Xeon 6760P, BIOS 1.2,
SPEC CPU2017 cpu2017-20250506-48072 and cpu2017-20250506-48074:
https://www.spec.org/cpu2017/results/res2025q2/cpu2017-20250506-48072.html
Use its cache/prefetch settings as candidates; do not copy HPC/SNC=Enabled.
Latency policy separately references Intel 826934 (Xeon 6 Performance and Power
Profiles). Check the current firmware registry before staging any opt values.

### Aivres / KAYTUS BIOS opt

HGX profiles use CPU vendor and complete BIOS capabilities, without model whitelists.
Intel candidates disable SNC, VMX and Hardware Prefetcher. AMD candidates use NPS1,
disable SVM and L3 Cache as NUMA. Exposed node/socket interleaving and virtual NUMA
controls must also be disabled. Validate every target using the firmware registry,
stage with the parent BIOS ETag, read all targets back, and never reboot automatically.
Observed KR9288 / BMC 2.03.ef lacks AttributeRegistry, so automatic opt is refused;
manual --set remains available. Sources, policy overrides and acceptance gaps are in
[the profile notes](bios-profiles/aivres/README.md).

## 6. How to extend

### Add a sensor subject (beyond fan/psu/temp)

1. Add the subject name to `config.CAPS` (`arguments.SUBJECTS` derives from it).
2. Create `caps/<subject>.py` implementing `collect(device) -> list[reading]`,
   chaining fallback steps with `ladder.first([...])`; reuse `caps/common.py`.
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

1. Add `subject → supported roles` to `config.INFO_SUBJECTS`, and declare actions
   in `config.INFO_ACTIONS` / read words in `config.INFO_READ_WORDS` as needed.
2. Create `subjects/<subject>.py` implementing
   `collect(device, action, options) -> list[str]`, returning **complete output
   lines** (with the `<node>: ` prefix); reuse `subjects/common.py`. If the
   subject has role-specific fixed paths (like the ps NVIDIA endpoints), branch
   on `device.role` first and dispatch compute to `device.odm.<subject>` (power's
   nvsw goes to `device.odm.nvswitch_power`).
3. Register it in `subjects/__init__.py`'s `HANDLERS`.
4. `arguments.INFO_COMMANDS` auto-generates `<prefix><subject>` per supported
   role; add `pyproject.toml [project.scripts]` entries and repo-root symlinks.
5. Add the reference implementation to `oem/base.Oem` (the GBXX convention) and
   override per vendor from the legacy scripts; fall back to `super()` when an
   endpoint is absent.
6. Add `tests/test_subjects.py` cases; `FakeRedfish` gains a `post()` — see the
   existing cases for the boilerplate.

### Add a role prefix

Add `prefix → role` to `config.ROLE_PREFIXES` (e.g. `ib` → `ibswitch`) and the
matching group to the inventory; commands and `_role_hosts` filtering take
effect automatically.

### Add an ODM

1. Create `oem/{hgx,nvl}/<odm>.py`, subclass `oem/base.Oem`, set `name`/`fan_chassis`, and
   implement `fan_control` as needed.
2. Register it in `oem/__init__.py`'s `_MODULES`; add aliases to `_ALIASES`.
3. If the ODM's identity string is special, add a marker to `model.SIGNATURES`
   (mind the order).
4. If its **data reading** also differs from the generic path, prefer adding a
   targeted step in the `caps/*.py` ladder (the Wistron-specific
   `Sensors/Chassis_0_FAN_*` is hit via `_from_sensors`) rather than rewriting
   the whole collection in the ODM module.
5. For reads and writes, follow
   [Endpoint selection for all management commands](#endpoint-selection-for-all-management-commands).

### Add a transport

Add `transport/<name>.py` exposing a minimal interface (e.g. `get/post`) and
wire it into `Device` in `runtime._device`. Raise `errors.TransportError`
uniformly.

## 7. Testing and verification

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

### Real-hardware smoke test (required after an interface change)

```sh
# generate an inventory from an existing hosts.list
./nodetools inventory import /path/to/hosts.list /path/to/passwd.sh /tmp/nt.ini
./nodetools inventory show -i /tmp/nt.ini | head

# single host drill-down to confirm fields (prefix names the role)
./nodefan  vdc1-pro2-t10-gpu-cp-01 -i /tmp/nt.ini
./nodetemp vdc1-pro2-t10-gpu-cp-01 -i /tmp/nt.ini --summary
./pspsu    vdc1-pro2-t10-gpu-pwr-01 -i /tmp/nt.ini

# batch and errors-only
./nodetemp vdc1-pro2-t10-gpu-cp-[01-03] -i /tmp/nt.ini --errors-only
```

**Note**: `--action` (fan `auto/max`) really changes device
state; test on a single, known-reversible machine first, never the whole batch.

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

HGX390 (KAYTUS KR9288-X3-A0-F0-01, BMC 2.03.ef) and HGX654
(Supermicro SYS-822GS-NB3RT, BMC 01.07.04.00) were checked against the
table above. Both passed reachability, sensors, monitoring, power state,
active and pending BIOS, boot entries, NICs, virtual media, FRU, BMC
identity and clock, and task list and detail queries. HGX390 had no
pending BIOS settings. Task details used BIOSSetup on HGX390 and 1 on HGX654.

Event logs, full inventory, firmware inventory, and firmware task queries
passed on HGX390 and on the HGX654 retest. `nodeeventlog status` paged
through all 4,096 entries. `nodefw show` and the compatibility command
`nodeinventory` share firmware reads and expanded all 80 components in
pages. `nodefw show` also includes BIOS and BMC summaries. `nodefw status`
returned four tasks.

#### Compute tray MAC acceptance

Run `nodemacs` for each compute tray model, generation, and BMC
firmware combination. Verify port identifiers and MAC addresses. Exclude BMC
management interfaces and all-zero or broadcast placeholders. Record the NIC
configuration, row count, and any missing, failed, or unverified resources.
Only BMC access is required, so run this check before OS deployment.

```bash
./nodemacs 'HGX[390,654]'
```

| B300 model | Verified BMC firmware | Compute MAC rows / GETs | `nodemon` GETs |
| --- | --- | ---: | ---: |
| Supermicro SYS-822GS-NB3RT | 01.07.04.00, 01.12.02.03, 01.12.05.00 | 6 / 1 | 9 |
| Aivres/KAYTUS KR9288-X3-A0-F0-01 | 2.03.ee, 2.03.ef | 12 / 30 | 3 |

Supermicro reads system EthernetInterfaces. Aivres/KAYTUS reads ports and
device functions from chassis NetworkAdapters. See `certified-reads.json` for
per-firmware request sequences, row counts and sanitized fixtures. Set the
BMC-verified `system_model` in inventory for direct reads on these two
models. See `inventory.hgx.example.ini`. Compute tray MAC collection via
Redfish on other models is pending hardware validation.

The BCM inventory contains 254 confirmed nodes. Fan and PSU completeness
checks each passed on 253 nodes. HGX169 reported Absent for all six fan
readings and the HGX613 BMC reported only five PSUs. Both repeated on isolated
retests and remain incomplete for their respective capability.

#### HGX direct-read coverage

The two verified B300 models were checked with automatic discovery and with
explicit inventory settings (`platform=hgx`, `generation=b300`, and
`oem=smc` or `oem=aivres`). Sensor IDs, names, and fields matched.
After confirming chassis coverage, set `temp_chassis_id=1` to read
`Chassis/1/Thermal`. The temperature collector falls back to discovery
when that endpoint returns no readings.

| Model or adapter | Adapter-defined direct reads | Hardware fan | Hardware PSU | Hardware temperature |
| --- | --- | --- | --- | --- |
| Supermicro SYS-822GS-NB3RT | fan, PSU, temp, inlet, monitor, compute MAC | 6 (6 → 1) | 6 (13 → 8) | 35 (91 ‡ → 1) |
| Aivres/KAYTUS KR9288-X3-A0-F0-01 | fan, PSU, temp, inlet, monitor, compute MAC | 40 (6 → 1) | 8 (6 → 1) | 71 (12 → 1) |
| AMI HGX | fan, PSU | Pending | Pending | Pending |
| BYD HGX | fan | Pending | Pending | Pending |
| Compal HGX | fan, PSU | Pending | Pending | Pending |
| Dell HGX | fan, PSU, temp | Pending | Pending | Pending |
| Gigabyte HGX | fan, PSU | Pending | Pending | Pending |
| Lenovo HGX | fan, PSU | Pending | Pending | Pending |
| Netweb HGX | fan, PSU | Pending | Pending | Pending |
| NVIDIA DGX B200/B300 | fan, PSU | Pending | Pending | Pending |

Cells show sensor counts and Redfish calls from discovery → direct read.
‡ On Supermicro's discovery path, 33 of the 91 calls returned HTTP responses
within the node deadline. One of its 35 temperature sensors lacked a numeric
reading in both modes. The remaining models and command families require
model-specific hardware validation.


### Archive Redfish evidence during direct-read acceptance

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
with the acceptance changes. Store it in `docs/redfish-archives/<platform>/<generation>/`.
The schema-2 `MANIFEST.json` indexes OEM, role, model, firmware and model-manifest
paths. Store detailed evidence in `manifests/<oem>/<role>/<model>.json`, grouping
firmware revisions of the same model. `samples[].file` is relative to the
platform/generation directory. `SHA256SUMS` covers the index, all model manifests
and archives. Update all three when adding evidence; see the
[archive layout](redfish-archives/README.md). Before pushing, review the archive for site
identifiers and credentials, verify the checksum, and run the associated offline replays.
See the [HGX B300 archive manifest](redfish-archives/hgx/b300/MANIFEST.json) for an example.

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

Automated replay covers fans, PSUs, temperatures, inlet temperatures and monitoring
for the three HGX B300 archives. Each model manifest lists unavailable compute MAC responses
in `replay_gaps` and firmware combinations awaiting capture in `missing_archives`.
The top-level index summarizes missing revisions in `missing_firmware`.
KAYTUS `2.03.ee` and Supermicro `01.12.05.00` still need a live capture.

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


## 8. Code style and commit conventions

### Keep commands concise

- Daily operations must use a few positional arguments and useful defaults. Use `COMMAND NODE(S) [ACTION]`; the default is a read-only query, without requiring an explicit `status`.
- File conversion takes inputs and an optional output directly. Use only `nodetools inventory import HOSTS_LIST PASSWD_FILE [INVENTORY]`, creating or merging `inventory.ini` by default. Do not restore inventory import `-i`, `--apply`, `--from`, a preliminary touch step, or a duplicate init command.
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


Help follows introduction, arguments, then one Examples section, as in nodebios.
Put examples in epilog, never description, preserving workflows and notes.
Normal, full and Chinese help keep this order. Merge advanced examples under
the same heading. The public help catalog checks layout, visibility and parsing.


### Consistent command order and debug support

Device commands use PROGRAM NODE(S) [RESOURCE] [ACTION] [ARGS].
Defaults are read-only. Use `nodefw NODE`, `nodefw -x NODE show`,
or `nodeos NODE bmc listuser`. Prefer node-first help/examples and preserve legacy syntax.
Every public command and independently parsed subcommand must support -x/--debug,
propagate it to execution and retain it across nested parsers. Redfish debug includes
reproducible curl requests, exact URIs and HTTP status. Test parser scopes,
help examples and actual stderr; standalone entrypoints are not exempt.

Debug acceptance must enumerate the complete public parser catalog, including
standalone audit modules, switch wrappers and gen_* scripts. A fixed list of
main roots is insufficient. New entries must be discovered and checked.
Exercise actual execution diagnostics, not only flag presence. Debug belongs
on stderr and must preserve JSON/JSONL/CSV output. Audit tools must reuse
cli._apply_defaults, inherit inventory request/node budgets and allow explicit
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
- Commit messages in English, imperative, explaining "why".
- Author is always `junli-nv <junliz@nvidia.com>` (already in `pyproject.toml`'s
  `authors` and used as the git identity); do not sign with anyone else's
  name/email.
- Real `inventory.ini` / `hosts.list` stay out of the repo (already in
  `.gitignore`); never commit passwords.

## 9. Known limitations and TODO

- HGX B200/B300 use `node*` commands. Complete read-only validation by OEM and
  actual model. See the table above for Supermicro and Aivres sensor results.
- Persistent PXE order was verified on the KR9288 with BMC 2.03.ef. Two network
  BBS entries were exchanged and checked in both the pending settings and the
  active BIOS after power-on. Boot group priorities were preserved.
  The KR9288 adapter rejects AUX reseat pending a confirmed model-specific interface.
- Non-`-gpu-nvl-` switches in the `Switch` group are classified as `switch` for
  now, with no matching capability (no `nvsw*` command hits them).
- Control actions (`--action`) cover only the confirmed IPMI raw / Redfish PATCH
  / racadm commands; read the matching OEM script before adding more bytes.
- Role commands filter out cross-role selections with an stderr notice;
  `nodelist`/`nodeping` are role-agnostic and cover everything. `nodeping`
  matches the legacy script and uses a single flood probe
  (`ping -M do -f -c 1 -W <t> -w <t>`), requiring the same privileges the legacy
  script did (root), and thus the same momentary burst as the legacy script.
  Hosts without a BMC address are grouped as `No BMC IP found` (per-host under
  `--long`).
- Not yet done: `nodesensors` (MetricReports telemetry), result
  persistence/alerting, structured output for remaining commands,
  `nodecable`/`nodeflapping` (SSH), `nodemon.ipmi`.
- Info subjects' `clear` (log clearing) and `reseat` etc. depend on external
  tools (`onecli`, `racadm`) or return empty bodies in the legacy scripts, so
  their output details are not compared one by one; re-read the legacy script
  before changing them.
- `ibswhc`, `spxswhc`, `ibswmon`, and `spxswmon` have been migrated. Verify log access and temperature alarms on reachable IB/SPX switches.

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

Four redacted master archives now cover SMC GB NVL 70.02.02.01,
Lite-On PF-1333-7RB and PF-1333-9RB r1.3.9, and NVIDIA N5500_LD 88.0002.1962.
See redfish-archives/nvl/gb300/MANIFEST.json and SHA256SUMS.
The broad captures are partial; limits, pending resources and transport errors remain
explicit. Every certified normal Redfish URI is captured and replayed through the
production Runner with exact request and row assertions. NVSwitch HSC is NVOS
evidence, not a successful Redfish replay.

Both fan and PSU runs selected 528 power shelves at actual --jobs 200.
Each delivered all 528 node results incrementally: 505 complete, 23 failed,
zero unclosed transports. Fan: 552 requests, 4.34s elapsed, 7.99s CPU.
PSU: 561 requests, 4.70s elapsed, 8.16s CPU. Peak RSS was 33864 KiB per run.
The shared failure set contains 16 connection timeouts, one authentication
failure, five empty readings and one missing module. These remain unresolved;
this is not full cluster acceptance. Site identity checks, inventory backup
and individual results stay in a restricted directory.

Archive tests now require every certified model/firmware to have an archive
or an explicit capture gap. Identity-read exceptions during device construction
also close the transport and preserve the original error; authentication and
interrupt cleanup have regression tests.

### Generic server support and compatibility extensions

Keep conventional models in `oem/generic/`, independently of HGX/NVL. Select the actual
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

The audit covered every OEM class and registry: DL325/DL380 are sibling HpeIlo adapters; Kaytus/Aivres, SMC fallback/B300 and Wistron fallback/GB300 share named protocol bases. HPE NVL GB200/GB300 have separate entrypoint classes. DGX B200/B300 retain the shared Blackwell entrypoint: fan/PSU fixed reads are legacy-unreviewed and splitting must not expand that exception without per-model evidence. Per-model separation remains pending that evidence. Vendor/role fallbacks such as DeltaPowerShelf and SmcNvl may be protocol parents; they do not certify unknown models.

HPE DL380/iLO 6 v1.80 hardware: switch PATCH returns InterfaceDisabledResetRequired/ResetRequired; the flag alone does not prove activation. SomePendingReset blocks even when true. Mount never resets iLO automatically. A separate test cleanup GracefulRestart confirmed Current, followed by HTTP/HTTPS mount, host NODETOOLS_TEST visibility and eject. Each already-enabled mount uses 10 GET + 1 POST. Original enabled flag restored, both slots empty, host Boot/PowerState preserved. See tests/fixtures/hpe_dl380_vm_readiness.json and the model manifest virtual_media_readiness_validation entry.

[HPE field reference](https://servermanagementportal.ext.hpe.com/docs/redfishservices/ilos/ilo6/ilo6_179/ilo6_manager_resourcedefns179)：`VirtualMedia.ProtocolEnabled`, `Oem.Hpe.ConfigurationSettings`.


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
