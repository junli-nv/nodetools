# nodetools

[Documentation index](docs/README.md) · [Developer guide](docs/DEVELOPMENT.en.md)

English | [中文](README.md)

A Python tool for managing vendor-specific generic servers, HGX compute nodes
and NVL systems over common Redfish, IPMI and SSH interfaces. It replaces the per-OEM `node*`/`nvsw*`/`ps*` shell scripts with one
`node*`-style command family, where the prefix names the role (compute tray,
NVSwitch, power shelf) and the suffix names the subject.

Three subject groups are implemented:

- sensors: **fan / psu / temp** (role-scoped; no NVSwitch fan command), plus **inlet** (air-intake check, compute only);
- info: **power / eventlog / inventory** (one set per role);
- boot: **boot / bootorder / netboot / macs / bios** (compute only, see below).

The tool's own output is always English (fields, status and log lines are never
translated); only the documentation is bilingual.

## Quick start

Copy [inventory.example.ini](inventory.example.ini) to `inventory.ini`, keep the
required vendor/model groups, then replace documentation addresses and `CHANGE_ME`
credentials. SMC/Lenovo component OEM placeholders must be resolved from the real
inventory before selecting those components.

```bash
cp inventory.example.ini inventory.ini
./nodelist --by-group
./nodefan dl380 check
./nodepower dl380 status --backend redfish
./nodepsu smc-gb300-01 --details
./nvswtemp wistron-gb300-sw01
./pspsu wistron-gb300-ps01 --details
```

`node*` manages compute, `nvsw*` NVL NVSwitch and `ps*` NVL powershelves.
Previously validated GB300 system vendors are SMC, Wistron and Lenovo; other
GB300 vendors remain unvalidated. The [retained baseline](docs/NVL-VALIDATED-BASELINE.json)
separates role history from per-capability certificates and missing historical detail.
[Hardware evidence](docs/hardware/README.md) and its [index](docs/hardware/MANIFEST.json)
organize BIOS profiles and Redfish archives together by vendor/model.


`scan` is **not required**: `nodelist`/`nodeping` and every `node*`/`nvsw*`/`ps*`
command run without it. `scan` only speeds up `fan`/`psu`/`temp` by caching each
BMC's Redfish map; without it those commands fall back to live discovery, and
`power`/`eventlog`/`inventory` never read the map.

Recommended order (step 0 once; step 2 optional):

```sh
# 0) generate the inventory (once). Each hosts.list line is `DeviceType Hostname BMC_IP`
./nodetools inventory import hosts.list passwd.sh

# 1) see what exists and which BMCs are reachable (no scan needed)
./nodelist                      # aggregated node list by role
./nodeping --long               # per-node BMC reachability

# 2) optional: scan once to cache the Redfish map per machine type (speeds up fan/psu/temp)
#    for GB300, select one compute tray, one NVSwitch and one power shelf
./nodetools scan cp01 nvl01 pwr01 --timeout 5

# 3) start using it
./nodetemp  cp[01-18] --summary # one summary line per node
./nodepower cp01                # power state (read)
./nodeeventlog cp01             # HMC event log
./nodetools nodefan cp01 check  # read fan health
```

Use `inventory import hosts.list passwd.sh` to create or merge `inventory.ini` in one step.
The target need not exist. Existing host settings and conflicting addresses are preserved. Credentials remain protocol-specific; output mode is 0600.

```sh
./nodetools inventory import hosts.list passwd.sh
```

### Inventory sources and credentials

BCM is optional. Edit a platform inventory template directly, or write a
`hosts.list` using `DeviceType Hostname Management_IP`, for example:

```text
PhysicalNode cp01 192.0.2.11
NVSwitch nvlsw-01 192.0.2.41
PowerShelf shelf-01 192.0.2.51
IBSwitch ib-leaf01 192.0.2.61
EthernetSwitch eth-leaf01 192.0.2.62
```

An optional editable credential file can be created without BCM:

```bash
./gen_passwd.sh -o passwd.sh
# Edit passwd.sh and fill in your credentials.
./nodetools inventory import hosts.list passwd.sh inventory.generated.ini
```

`gen_passwd.sh` creates a template; it does not query BCM or overwrite an
existing credential file. The original `cmsh` lookup notes remain available.
The importer reads assignments and simple variable references without executing
the file. Legacy `bmc_username` and role-specific `_pass` fields map to the
current inventory names. Legacy IB/SPX fields are preserved for compatibility;
current switch SSH commands use OpenSSH configuration/keys or `SSHPASS`.
Credential templates and inventories written with `--passwd-file` use mode 0600.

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


On a BCM management node, the optional exporter supplies the same input format:

```bash
./gen_hosts.sh -o hosts.bcm.list
./nodetools inventory import hosts.bcm.list passwd.sh inventory.generated.ini
```

Only `gen_hosts.sh` needs `cmsh`. It reads BCM, validates management addresses,
and atomically writes PhysicalNode/NVSwitch/PowerShelf records. Query errors,
missing data and empty results preserve the existing output. Add IB/Ethernet
records manually. Generated inventories work independently of BCM. Use
`inventory import` to merge hosts and credentials.

### Inventory groups and help

Use the single [inventory.example.ini](inventory.example.ini). It includes vendor/model groups, NVL compute/switch/shelf roles, credential routing and query examples. Copy it to inventory.ini, keep the models you need and replace placeholders.
Import the host list and credentials together. Legacy SMC/AVR labels become selectable inventory groups.
Use bare ranges such as HGX[531-602] in group sections to reference hosts already defined in the inventory.

```bash
./nodetools inventory import /path/to/hosts.list /path/to/passwd.sh
./nodelist --by-group
./nodelist --by-group --group SMC-L1POD2
./nodebios --help       # English (default)
./nodebios --help-zh    # Chinese
./nodebios --help-full-zh
```

### Host reachability and structured readings

```sh
./nodealive HGX390
./nodealive 'HGX[390-394]' --slurm --errors-only
./nodealive 'HGX[390-394]' --slurm --json
./nodepower HGX390 status --json
./nodepsu 'HGX[390-394]' --json
```

`nodealive` checks BMC ping, power, host ping, and the SSH service separately.
It connects to the node name by default, or uses `ssh_host` from inventory.
`--slurm` includes scheduler state. Exit code 1 means at least one node is
degraded. The SSH check reads the server's handshake.

`nodealive`, `nodeping`, `nodepower` status, and sensor queries accept
`--json` or `--format json` and emit one JSON record per node. Version 1
records have `node`, `command`, `role`, and `status`. Sensor records have
`readings` and `error`, with per-sensor health under `health`. Missing
readings are `null`. `nodemon --json` is an alias for the existing `--format json`.

Sensor text, details and CSV show whole watts, °C, RPM and percentages, with one decimal place for volts and amps. Missing readings show NA. JSON and health checks retain collected precision.

### IB and SPX switch health

Add switches under `[switch]` in `inventory.ini`. `host` is the SSH management
address, `ssh_host` can override it, and `ssh_user` sets the login name.
Authentication follows the OpenSSH configuration.

```sh
./ibswhc 'ib-leaf[01-04]'
./spxswhc 'spx-leaf[01-04]'
./spxswhc spx-leaf01 --dry-run
./spxswhc spx-leaf01 --checks ./my-checks.sh
./ibswmon 'ib-leaf[01-04]'
./spxswmon spx-leaf01 --count 3 --interval 5
```

Each switch emits one line. `EnvNG` shows abnormal environmental entries and
`TmpNG` counts matching syslog alarms. `NA` means the check could not read
the data. Edit `patterns` in `ibswhc` or `alarm_pattern` in `spxswhc`,
or supply a separate Bash check file with `--checks`.

`ibswmon` and `spxswmon` take one CSV sample by default. Each model has two temperature columns,
then fan direction, fan readings, and PSU status. Rows are printed as the hosts finish.
Missing values are `NA`. SSH failures go to stderr and the host still gets a CSV row.
Edit the `CHECKS` section or use `--checks` with five output lines in column order, using `NA` for missing readings.

## Install / run

No installation is required — run the launcher in place:

```sh
./nodefan cp[01-18]
```

Optionally install the console scripts (one per command):

```sh
pip install .
nodetemp --group compute --summary
```

## Commands

The prefix names the node role and the suffix names the subject, exactly like
the legacy scripts: `node` = compute tray, `nvsw` = NVSwitch, `ps` = power shelf.
GBXX uses all three prefixes; BXX only needs `node*`.

Compute-node `nodefan` lists speeds on one line per node. Choose the `nodefan` display unit during model onboarding. RPM is the default. Declare `fan_display_unit = "%"` only for models verified to expose only PWM or percentage. Missing RPM stays NA or an explicit error even when PWM is present. Never convert PWM or percentages to RPM. `nodefan NODE --details` lists all channels including PWM as ID, name, value, unit and health. Keep zero and missing RPM readings distinct. Health checks, summaries and JSON retain all channels. Use `check` for per-fan health and `--errors-only` to show exceptions. OEM adapters handle `auto` and `max`. On Netweb, `low` and `opt` set fixed 50% and 80% PWM, respectively. Run each tool with `--help` for action descriptions. Common options are listed below.

`nodemon` CSV for all compute nodes uses TIMESTAMP,NODE,MODEL,INLET_C,POWER_W,GPU_W,FAN_MIN,FAN_MAX (°C, W, RPM). SMC B300 reads total GPU power; B200 remains NA. CSV readings round to whole numbers for all vendors. All unavailable monitor readings are NA without separate missing-value messages. Mixed batches use this header. Use nodepsu for supply details. Supports --count, --interval and --json.

On Lenovo GB300, `PSU_79_W` and `PSU_84_W` are the BMC's HSC0 and HSC1 power readings. If instantaneous node power is unavailable, `POWER_NODE_W` uses the BMC's chassis power average. JSON marks it with `aggregation: average`.

```bash
./nodemon 'HGX[390,474]'
./nodemon 'HGX[390,474]' --interval 10 --count 6 --format json
```

For single-phase PSUs that report only current, supply the site voltage and power factor. Replace the example values with those of your feed.

```bash
./nodemon HGX390 --psu-voltage 230 --psu-power-factor 0.95
```

You can also set `psu_input_volts` and `psu_input_power_factor` as host or group variables in the inventory. CLI flags override the inventory. Measured voltage and power factor take precedence.


PSU output defaults to `ID,Health,Reading`. Use `nodepsu --details HGX390` for name, manufacturer, model, firmware, health, input watts and output watts. Missing fields appear as `NA`.
Ctrl-C exits read-only sensor queries immediately with status 130.

```
# sensors
nodefan  <noderange> [status|check|auto|max|low|opt]
nodepsu  <noderange> [status|check]
nodetemp <noderange>
nodemon  <noderange> [--count N] [--interval SEC] [--format csv|json]
nodeinlet <noderange> [check] [--target C] [--tolerance D]
nvswpsu  <noderange> [status|check]
nvswtemp <noderange>
psfan    <noderange> [status|check|auto|max]
pspsu    <noderange> [status|check]
pstemp   <noderange>

# info
nodepower    <noderange> [status|on|off|cycle|reset|reseat]
nodeeventlog <noderange> [status|bmc|hmc|clear]
nodeinventory <noderange>
nvswpower    <noderange> [status|on|off|cycle]
nvsweventlog <noderange> [status|bmc|clear]
nvswinventory <noderange>
pspower      <noderange> [status|on|off|cycle|reset|reseat]
pseventlog   <noderange> [status|clear]
psinventory  <noderange>

# boot (compute only)
nodeboot      <noderange> [pxe|disk|bios|cdrom]
nodebootorder <noderange>
nodenetboot   <noderange> [list|status|prefer|pxe]
nodemacs      <noderange>
nodebios      <noderange> [status|base|pending]
nodevm        <noderange> [status|enable|mount|umount|insert|eject|stop|media|lic] [image]

# console (compute only)
nodeconsole   <noderange> [open|close]        # SOL serial console

# general
nodelist [selector] [--long | --by-group]
nodeping [selector] [--long] [--ping-timeout S]
nodetools scan <host> [<host> ...] [--timeout S] [--clear]
nodetools inventory import HOSTS_LIST PASSWD_FILE [INVENTORY]
nodetools inventory show [INVENTORY]
```

`nvswpsu` and `nvswtemp` use SSH to read NVOS telemetry. Set `nvswitch_os_user` in inventory and optionally override the hostname with `nvswitch_os_host`. Password login requires `sshpass` and uses `nvswitch_os_password` when set, falling back to the legacy `nvswitch_os_pass` field. For trays with HSC DC input, `nvswpsu --details` reports `HSC-DC-IN,volts,amps,watts`. Use `pspsu` for rack power-shelf PSU modules. `-x` shows the NVOS SSH hostname, connection IP, username, plaintext password, and password source.

Any command also works as `nodetools <command> ...`, and the legacy short
names `list`/`ping` are aliases for `nodelist`/`nodeping`.

Running a command with **no arguments** (e.g. `./nodepower`) prints that
command's usage and exits non-zero instead of falling back to the whole role
group; select the whole role explicitly with `--all` (or `--group G`).

* `noderange` is a hostlist expression (`cp[01-18]`), an inventory group name,
  or a hostname. It is narrowed to the role named by the prefix. Use
  `--group G` / `--all` instead (both also narrow to the command's role).
* Sensor commands read status by default. Fan modes depend on the OEM. PSU queries are read-only. Device power actions use the `power` commands.
* Sensor output is comma-separated fields; info commands print verbatim
  `<node>: <line>` lines (see below).
* `nodetemp` displays `ID,Name,Health,Reading` for each sensor.
* `nodeinlet` defaults to one line per node, for example `HGX390: 22`. Use `check` to see the threshold verdict.
* `nodeinlet` (compute only) reports the chassis air intake (on GB200 the
  `Chassis_0_Front_IO_Temp_0` sensor; other ODMs use `Inlet_Temp`/`Ambient_Temp`
  and so on), excluding internal inlets such as processor modules and the PDB.
  Each reading is judged against the expected inlet temperature (`OK`/`HIGH`/
  `LOW`; default target 25 C, tolerance +/-5, i.e. 20-30 C is OK, tunable with
  `--target` / `--tolerance`). The intake sensor lives on a single chassis, so
  `nodeinlet` probes chassis in priority order and stops at the first hit (no
  full chassis walk, no scan template) -- roughly one Redfish request per node.
  NVSwitch trays and power shelves expose no chassis air-intake
  sensor over BMC, so no `nvswinlet`/`psinlet` is generated.

### Info commands (power / eventlog / inventory)

Each of these commands corresponds to **one legacy script** and matches its
output verbatim:

* **power** — `nodepower` defaults to IPMI. Use `--backend redfish` to select Redfish. `reseat` uses the vendor adapter. Scoped or shared BMCs require Redfish for ordinary writes.

  IPMI status reads retry transient communication failures at most twice within the existing request timeout and node deadline. Authentication/privilege errors and power writes are not retried. Explicit IPMI does not switch protocols. Compare with `./nodepower 'HGX[390-443]' status --backend redfish`; legacy `nodepower.avr` status also uses Redfish.
  `nvswpower`/`pspower` are NVIDIA-only
  infrastructure, using the Redfish reset (`Systems/System_0`
  `ComputerSystem.Reset`) by default; Compal NVSwitch uses `Systems/Self` with
  `reseat` as `FullPowerCycle`.
  The legacy NVSwitch adapter maps `cycle` to `PowerCycle`. The discovery
  adapter provides `status` for NVSwitches with resource selectors, including
  GB300 site inventory with `system_id=System_0`.
  `nodepower status` displays consistent Redfish and IPMI states such as `On` and `Off`, with `N/A` when unavailable. The Redfish status query can select the sole host that reports a valid power state from a multi-member Systems collection.
* **eventlog** — `nodeeventlog` reads `[HMC]` by default
  (`HGX_Baseboard_0` EventLog), `bmc` reads `[BMC]` (IPMI SEL), `clear` clears
  the BMC/HMC logs; each OEM overrides its own Sel/PlatformLog/BIOS collection.
* **inventory** — reads `UpdateService/FirmwareInventory` (compute line
  `name:Id Version`, nvsw/ps line `name: Id Version`; AMI/BYD/GIGABYTE/DGX/
  Lenovo override as their scripts do).

### Boot commands (boot / bootorder / netboot / macs / bios / vm)

These only make sense for **compute trays** (`nvsw*`/`ps*` have no such
subject). The default NVIDIA GBXX implementation matches the legacy scripts
verbatim and each ODM overrides its own endpoints (falling back to the base
class when an endpoint is absent):

* **boot** — `nodeboot` defaults to IPMI for the next boot (PXE by default). Use `--backend redfish` for a Redfish `Once` override. Writes to a configured `system_id` or a shared BMC require Redfish. The command reports failures for the selected backend. On Supermicro B300, `bios` sets and verifies a one-time UEFI override.
* **bootorder** — `nodebootorder`: reads `BootOptions` and
  `Systems/<id>`'s `Boot/BootOrder`, printing `Id`/`DisplayName`/
  `UefiDevicePath` per entry.
* **netboot** — `nodenetboot` lists PXE entries by default and with `status`. `prefer` sets persistent priority by adapter attributes. On KAYTUS KR9288, `status` shows both active and pending PXE order.
* **macs** — `nodemacs HGX390` reads compute tray MAC addresses from the BMC before OS deployment.
* **bios** — `nodebios [status|base|pending]`: `status` reads current BIOS
  settings (vendor noise keys filtered out). `pending` reads staged settings.
  `base` writes the BIOS preset on supported models.
* **vm** — `nodevm [status|enable|mount|umount|insert|eject|stop|media|lic]
  [image]`: virtual media (mount/eject an ISO). Writes require explicit adapter support. NVIDIA NVL/AMI (discovers
  `BMC_ID`/VMI dynamically, uses `AMIVirtualMedia.EnableRMedia` +
  `VirtualMedia.InsertMedia`); Compal/Netweb/Aivres/SMC/Dell implement their
  own (Dell goes through `racadm remoteimage`). `image` accepts `smb://`
  (Compal/Netweb/GBXX), `http://` (SMC/Dell) or `nfs://` (Aivres);
  `--vm-user`/`--vm-password` override the SMB credentials.
  `mount URL` runs the OEM's complete workflow. `insert URL` is an alias.
  AMI, Compal, Netweb and Dell enable remote media before inserting it.
  Aivres mounts the NFS directory and inserts the supplied ISO. Its `eject`
  also requires the ISO URL. SMC inserts directly. Use `status` to inspect media.
  Compal supports an explicit `stop URL` through its stop-media endpoint if
  normal eject fails. Netweb `stop URL` uses standard eject and matches the
  full mounted URL reported by the BMC.

On Wistron GB300, `nodebios pending` follows the BIOS `SettingsObject`.
`nodenetboot status` defaults to the host system `system`, with an inventory
`system_id` override. `nodevm status` lists slots on that host system.
CIFS mount and eject were validated on hardware. Use `nodevm HOST mount
smb://SMB_HOST/share/probe.iso` to mount and `nodevm HOST eject URL` to eject
by the full CIFS URL.

> Note: `nodebios base` writes the BIOS preset. Supported models set both SNC and CPU virtualization to disabled. The standard Redfish path requires both controls and verifies pending readback. On Supermicro SYS-822GS-NB3RT it verifies the pending values. Wait four minutes after staging, then run `nodepower HOST cycle`. Verify active settings with `nodebios HOST status` after reboot and check NUMA topology once the OS boots. `pending` is read-only. On some models `nodenetboot` **modifies** the BMC/BIOS;
> `nodevm`'s `enable`/`mount`/`insert`/`eject`/`umount`/`stop` are writes too.

With `-x`, IPMI requests print the exact shell command to stderr.

### Console (nodeconsole)

Compute acceptance (CAP-CONSOLE) requires a real host serial prompt or output and verified cleanup after Ctrl-] on at least one authorized backend. A BMC shell alone is insufficient. Use `nodeconsole HOST open --console --no-log --no-reconnect` on an available port. This mode skips pre-deactivation. Legacy IPMI open can disconnect another session. IPMI and SSH logs omit local input but may contain remote echoes.

`nodeconsole HGX390` uses IPMI SOL by default. Use `nodeconsole HGX390 --ssh` for a BMC with SSH serial access. SSH connects to the BMC address on port 22 by default. Inventory may set `sol_ssh_host`, `sol_ssh_port`, `sol_ssh_user` and the vendor's `sol_ssh_command`. OpenSSH handles authentication. A normal SSH exit ends the session. With `--console`, the SSH log records output only.

On Dell XE9780, `nodeconsole NODE --ssh --console` requires `sol_ssh_profile=dell-xe9780` on the inventory host or group and runs `console com2` using `sshpass` and the inventory password for the default BMC address, account and port 22. An explicit console command takes precedence. Use `--ssh` alone for a normal SSH session.

On the tested Supermicro HGX609, run `nodeconsole HGX609 --ssh --console`. At the ATEN SMASH-CLP `->` prompt, enter `start /system1/sol1` to open SOL. Press `Ctrl-]` to detach.

On Aivres HGX390, SSH reached the BMC management shell, whose built-in help listed no SOL entry. IPMI reports SOL enabled on this node. Use the default IPMI backend with `nodeconsole HGX390`.

* `open` (default) runs `sol deactivate` then `sol activate usesolkeepalive`
  (cipher 17, `-N 5 -R 5`), taking over one node's SOL on the terminal; with
  several nodes only the first is used.
* `close` runs `sol deactivate` in parallel and prints `<node>: <line>` (nothing
  is printed for empty output).
* `--console` (alias `--interactive`) enables a pty session: JSON Lines log
  (`--log-file` / `--log-dir`, default `logs/`), reconnect on drop
  (`--reconnect-attempts`/`--reconnect-delay`), and `Ctrl-]` to detach locally.
  It requires exactly one node and a TTY on stdin/stdout, else it exits rc 2.

### List, then check only the reachable nodes

```sh
./nodelist                             # what nodes exist (aggregated)
reachable=$(./nodeping --long cp[01-18] \
            | awk -F: '/pingable/{print $1}' | paste -sd, -)
./nodetemp "$reachable" --errors-only
```

### Options

| Option | Meaning |
| --- | --- |
| `--inventory FILE` | inventory file (default `inventory.ini` or `$NODETOOLS_INVENTORY`) |
| `--group G` | select an inventory group (repeatable) |
| `--all` | select every host |
| `--summary` | one summary line per node (sensor commands only) |
| `--errors-only` | print only non-OK lines |
| `--jobs N` | parallel workers (default 18) |
| `--timeout S` | per-request timeout (default 10) |
| `--action A` | control action (alias for the positional action) |
| `--target C` / `--tolerance D` | `nodeinlet` expected inlet temperature (default 25) and allowed band (default 5, i.e. 20-30 C) |
| `--user` / `--password` | override the BMC credentials |
| `--ipmi-env` | pass the IPMI password via `IPMI_PASSWORD` (`ipmitool -E`) |
| `--console` / `--interactive` | `nodeconsole` pty session (single node) |
| `--cipher N` | `ipmitool -C` cipher (default 17) |
| `--log-file` / `--log-dir` / `--no-log` | session log path/dir/off |
| `--reconnect` / `--no-reconnect` | reconnect after a drop (`--console`: on) |
| `--reconnect-attempts` / `--reconnect-delay` | tries/interval (default 3 / 5s) |
| `--no-cache` | skip the scan-map cache |
| `--help-full` | Show full help for the current command, including common options hidden in concise help. |
| `-x`, `--debug` | Backend, endpoint, username and status on stderr. Redfish and IPMI traces omit passwords. Supply credentials separately for replay. Review logs before sharing. |

## Inventory

Inventory import maps legacy `Switch`, `NVSwitch` and `NVLSwitch`
labels to `[nvswitch]`, regardless of hostname. Use `IBSwitch` / `SPXSwitch`
for fabric switches under `[switch]`. Reimport can restore NVSwitch membership
for old entries with an unknown role. Import writes the validated result directly.
Explicit roles and address conflicts keep their original settings.

Compute trays, NVSwitches and power shelves share Redfish debug output:

```text
[redfish:nvlsw-01] curl -k -s --user root:CHANGE_ME --globoff -L -H 'Accept: application/json' https://192.0.2.41/redfish/v1/Systems
[redfish:nvlsw-01] GET '/redfish/v1/Systems' HTTP 403
```

Copy the line starting at `curl` to reproduce the request; optionally append
`| jq`. Credentials, URLs and JSON are shell-quoted, including query parameters.


Ansible-style INI; see `inventory.example.ini`. Each host carries its BMC
address via `host=`. Credentials are role-scoped and resolved with precedence
`[all:vars] < group :vars < per-host inline`:

| Role | Credential variables |
| --- | --- |
| compute Redfish | `bmc_username` (`bmc_user`) / `bmc_password` |
| compute IPMI | `ipmi_bmc_username` / `ipmi_bmc_password` |
| nvswitch | `nvswitch_bmc_user` / `nvswitch_bmc_password` |
| powershelf | `powershelf_bmc_user` / `powershelf_bmc_password` |

One OEM can have multiple platforms. Use `platform=hgx` for B200/B300,
`platform=nvl` for GB200/GB300, and `oem=dell` to identify the manufacturer.
The HGX template has SMC/AVR and POD groups; the NVL template follows Wistron inventory. Custom hardware groups can declare `role=compute`.
Use `role=nvswitch` or `role=powershelf` for the corresponding devices. The three
built-in role groups still infer their roles. For hosts in multiple groups,
later memberships take precedence among group variables. Inline settings take precedence
over all group variables.

Omit `platform` or `oem` to detect them from the BMC. Run
`./nodetools inventory show -i inventory.ini` to see the configured values.
`auto` indicates automatic detection. Run `./nodevm --group dell_nvl`
to query Dell NVL virtual media. Dell NVL currently provides read-only Redfish
status. Mount and eject require a verified adapter.

Use `generation=gb200` or `gb300` (or `b200` / `b300` for HGX) to override
BMC model detection. It is optional. Set the OEM per device, for example
`oem=nvidia` for an NVSwitch or `oem=liteon` for a power shelf. On a shared BMC,
`system_id` selects the power system, `manager_id` selects the log manager, and
`chassis_id` scopes chassis and sensor queries. Firmware inventory is BMC-wide.
Unmapped infrastructure uses read-only Redfish discovery. Writes require a
verified adapter.

The `[nodehealth:defaults]` section sets run defaults: `jobs`, `timeout`
(per request) and `node_timeout` (whole-node request budget including identification, default 30 seconds).
Use `--node-timeout S` to override `node_timeout`; once it is spent a slow BMC is abandoned
instead of hanging the run. Both overrides work with `nodefru`, `nodetask`, `nodebmc`, `nodefw`, sensors, status queries and `scan`. Increase the node budget when scanning a large BMC.

```sh
./nodefru 'HGX[390-394]' --timeout 20 --node-timeout 60
```

If a read-only text query times out without a value, stdout retains a line such as `HGX390: NA` and stderr reports the reason. Other nodes continue and the command keeps a failing exit status. CSV and JSON retain their existing representations for missing data.

For `nodeping`, `--timeout` is an alias for `--ping-timeout`. Switch checks and monitoring apply `--timeout` per switch per round. `redfish dump` accepts `--node-timeout` as an alias for `--seconds`. `nodeconsole --timeout` bounds SOL deactivation requests. Firmware uploads use vendor-specific timeouts.

Use `redfish_timeout` for response reads and `redfish_connect_timeout` for
connection establishment, both in seconds. Set global values in
`[nodehealth:defaults]`, then override them in `[group:vars]` or on a host line.
The read default is 8 seconds, with an existing inventory `timeout` as a fallback.
Connection setup defaults to 3 seconds and is capped by the read timeout.
An explicit `--timeout` overrides `redfish_timeout`. `node_timeout` still limits the whole node.

Generate a starter file from a `DeviceType Hostname BMC_IP` hosts.list:

```sh
./nodetools inventory import hosts.list passwd.sh
```

`inventory.ini` contains real addresses/credentials and is git-ignored.

Inventory commands list firmware by default. Select a view for hardware identifiers, GPU serial numbers, or BMC tasks.

```sh
./nodeinventory HGX390 --details
./nodeinventory HGX390 --gpu
./nodeinventory HGX390 --tasks
```

Use `nodefw show NODE` for firmware versions. `nodeinventory NODE` retains its existing output format and its `--details`, `--gpu`, and `--tasks` views.

On Supermicro and Aivres/KAYTUS, `nodebios NODE --set KEY=VALUE` stages
a pending BIOS setting. Use `Group.Attribute=value` for nested KR9288 settings.
Check attribute names and types with `nodebios NODE`. Schedule the reboot separately.

SMC HGX `opt` selects a candidate Intel profile by BIOS capability, without a
model whitelist. All eight target attributes and registry values must be
supported; new models must advertise their BIOS settings resource. SMC NVL is
unsupported. Intel CPU identification is required; AMD opt is not implemented,
but manual `--set` remains available on AMD. Preview before staging; opt never reboots automatically. Generic
compatibility does not certify new hardware or performance. Manual `--set`
remains independent and cannot be combined with `opt`.

```bash
./nodebios NODE opt --dry-run
./nodebios NODE opt
./nodebios NODE --set SNC=Disabled
./nodebios NODE pending
```


Aivres/KAYTUS HGX provides `nodebios NODE opt --dry-run` and `nodebios NODE opt`.
Intel candidates disable SNC, VMX and hardware prefetch; AMD uses NPS1 with SVM
and L3 NUMA splitting disabled. The target is one NUMA domain per socket.
Every target requires a writable registry value and pending readback; opt never reboots.
Observed KR9288 / BMC 2.03.ef lacks a registry and refuses opt; manual `--set` remains.
See [sources and gaps](docs/hardware/aivres/hgx/kr9288-x3/bios-profiles/README.md).

### Network boot priority by adapter

```bash
./nodenetboot 'HGX[600-602]' list --type cx7
./nodenetboot 'HGX[600-602]' prefer --type cx7 --port 2 --dry-run
```

### Dell XE9780

Run `nodenetboot NODE list` first. For example, `nodenetboot NODE prefer --slot 6 --dry-run` previews all matching IPv4 ports in physical order. Use the actual slot. Omit `--dry-run` to stage one node. A port filter narrows the selection. Unselected entries retain their order.

Stage BIOS changes with `nodebios NODE base` or `opt` after previewing them. Review `nodebios NODE pending` and `nodebios NODE apply --dry-run`. For BIOS alone use `nodebios NODE apply`. If Settings differs from Current, verify the entire list before supplying `--boot-order` with the exact comma-separated Settings identifiers. A stale Settings list can undo the working order. Check `nodebios NODE jobs`. Scheduling requires RACADM and never reboots. Verify BIOS, UEFI BootCurrent and BootOrder after a separately planned reboot.


`list` shows the available model, slot, port, PCI address, and UEFI path.
Combine `--type`, `--vendor`, `--slot`, `--port`, `--pci`, `--link`, `--mac`, and
`--uefi-path`. Unknown fields appear as `-`. `prefer` defaults to IPv4.
Use `--family ipv6` for IPv6 or `--family all` for both families. Multiple matches move together in their current order.

On Supermicro, `prefer` reorders BIOS `UEFINetwork` and moves the network group
ahead of disk if needed. On GBXX, it updates persistent `BootOrder` through the
advertised settings resource when available. The entire batch must pass
preflight before submission. The tool reads the order back. Reboot separately.
Preview shows any existing boot override. Legacy `pxe` keeps the OEM action,
while the generic IPMI path now sets one-time PXE.

### BMC tasks, clock, and serial numbers

```bash
./nodetask HGX601
./nodetask HGX601 1
./nodebmc HGX601
./nodebmc HGX601 time
./nodebmc HGX601 time --set '2026-11-24T20:00:00+08:00'
./nodebmc HGX601 reset
./nodefru 'HGX[601-602]'
```

`nodetask` reads Redfish task state and progress. `nodebmc` shows BMC information by default. `time` reads the clock and `time --set` writes it on supported Redfish Managers. `reset` restarts the management controller. Writes and resets require one node. `nodefru` reads the system serial, with the primary IPMI FRU product serial as fallback.

`nodetask` lists every task currently retained by the BMC, including successful, failed, and running tasks. Use `nodetask NODE ID` or `--task ID` to read its timestamps and BMC messages. Old IDs may disappear when the BMC clears its records.

These queries and `nodefw show`, `status`, and `check` accept node ranges. They use the inventory worker count by default. `--jobs` overrides it, and results print as each node finishes.

### Firmware inventory and updates

```bash
./nodefw show HGX601
./nodefw show 'HGX[600-602]'
./nodefw status HGX601
./nodefw check HGX601 bmc /path/to/official-bundle.zip
```

`show` reads BIOS, BMC, and component versions exposed by Redfish. `status` reads
BMC tasks and accepts `--task ID`. Both work across vendors that expose the
corresponding Redfish resources.

`check` validates the target, package, and prerequisites. The first update
adapter supports the official Supermicro SYS-822GS-NB3RT bundle with BMC
`01.12.05.00` and BIOS `2.0`. Replace `check` with `update` to submit one component. For multiple nodes, use
`update 'HGX[600-602]' bmc /path/to/official-bundle.zip --jobs 2`. The job count limits concurrent uploads. BIOS updates require the paired BMC version and a
powered-off host. Use `--reflash` to write the installed version again.
After `ACCEPTED`, confirm completion with `status` and read back the installed
version with `show`.

### IPMI fan presets

Fixed IPMI raw sequences are bundled in `nodetools_runtime/fan-profiles.ini` and
use the existing OEM dispatch rules. OEM adapters handle modes selected dynamically.

```bash
./nodefan NODE max --dry-run
./nodefan NODE max --fan-profiles ./local-fan-profiles.ini --dry-run
```

Each local `[profile:name]` requires `platform`, `oem`, `role`, and the full
`model` reported by the BMC. Define actions such as `auto` and `max` with one
space-separated raw sequence per line. Hexadecimal and decimal bytes are
accepted. With a local file, each target must match a profile with the requested
action. Remove `--dry-run` to execute the sequence after reviewing the plan.

In the fan INI, `[DEFAULT]` sets `ipmi_timeout = 8` seconds to wait for an
IPMI raw response (`ipmitool -N`). `ipmi_retries` sets `-R`. A `[profile:name]`
can override either value, and a local file can supply its own `[DEFAULT]`.
`--timeout` and `--node-timeout` still bound a single invocation and the whole node.

## Output

Sensor lines are `<node>: <field>,<field>,...`, matching the legacy scripts so
`grep -v ,OK` still works:

```
<node>: <id>,<name>,<speed>,<health>     # fan
<node>: <id>,<health>,<reading>          # psu, temp
```

Example:

```
vdc1-pro2-t10-gpu-cp-01: Fan_1,Front_Fan_1,8500,OK
vdc1-pro2-t10-gpu-cp-01: PSU_1,OK,1318.8
```

`--summary` prints `<node>: <CAP>,<role>,total=N,OK=N,nonOK=N`.

Info commands do not use the CSV/summary model; they print `<node>: <line>`
verbatim (eventlog tags BMC/HMC with `[BMC]`/`[HMC]`), see "Info commands".

## Scanning and caching

Select one representative with a reachable BMC for each hardware type. The example uses a compute tray, an NVSwitch and a power shelf. Substitute their inventory hostnames and separate them with spaces.

```bash
./nodetools scan cp01 nvl01 pwr01 --timeout 5
```

This scans the listed devices. `--timeout 5` limits each request. After a successful scan, the CLI prints the cache file path for each device. Select an additional representative for each different model or firmware version.

A GB200 BMC fans out over dozens of chassis, and which chassis holds what is
vendor-specific and not always advertised (Wistron exposes a `Sensors`
collection that its chassis detail never lists), so `scan` probes the
collection endpoints directly and records, per chassis, how many
`Sensors`/`Fans`/`PowerSupplies`/`Temperatures` it exposes plus whether the
legacy `Thermal`/`Power` objects exist. Cache keys include vendor, manufacturer, model, reported BIOS and BMC firmware versions, and explicit inventory overrides. Matching devices share the map under `${XDG_CACHE_HOME:-~/.cache}/nodetools/scan/`.

`fan`/`psu`/`temp` read that map and only walk the chassis that can answer
(measurements: compute `fan` 0.9 s vs 11 s live, `psu` 8 s vs 22 s, `temp`
7 s vs 17 s). Without a map they fall back to live discovery, so nothing is
required up front. Re-scan any one node of a type to refresh it after a change,
or `scan --clear` to drop that type's template.

## Redfish snapshots and offline replay

On a host that can reach the BMC, select one representative device from
inventory. Each invocation accepts one host and uses four concurrent GETs
to that BMC by default. The default budget is 60 seconds and 600 requests.

```bash
./nodetools redfish dump cp01 --workers 4 --seconds 30 -o cp-snapshot.json
./nodetools redfish replay cp-snapshot.json nodebios
./nodetools redfish replay cp-snapshot.json nodefan check
```

The snapshot records resource paths, HTTP statuses, and JSON. When it reaches
a budget, it saves the captured data and reports pending resources and
transport errors. Repeat `--path /redfish/v1/Systems/system/Bios` to prioritize
additional resources. Offline replay uses the snapshot alone and distinguishes
observed HTTP 404s, transport failures, and uncaptured paths. IPMI, NVOS,
and write operations still require hardware validation.

Capture masks common credential fields, serial numbers, and addresses while
preserving resource IDs and OEM structure. Review vendor-specific fields and
resource IDs for site information before sharing a snapshot.

## How collection works

Each capability tries a ladder of backends and returns the first that yields
data, so a single build covers every ODM:

* **fan** — `ThermalSubsystem/Fans` → `Thermal.Fans` → `Sensors` (name filter)
  → IPMI `sdr type Fan`.
* **psu** — `PowerSubsystem/PowerSupplies` → (powershelf) Delta
  `AllSensors` → `Sensors` → IPMI `sdr type Power Supply`.
* **temp** — `Thermal.Temperatures` → `ThermalSubsystem/ThermalMetrics` →
  `TelemetryService/MetricReports` → `Sensors` → IPMI `sdr type Temperature`.

Hardware identification tracks platform, OEM and role independently. HGX covers B200/B300 and NVL covers GB200/GB300. Each platform can have multiple OEMs. NVL compute trays, NVSwitches and power shelves keep their inventory roles. `scan` reports all three dimensions.

Inventory host entries or group variables can override detection with `platform=hgx` / `platform=nvl` and values such as `oem=aivres` or `oem=compal`. Detection otherwise uses BMC identity and can use the hostname for the platform. OEM dispatch also works without a scan template. `--no-cache` skips the template but still reads BMC identity.

## Development

Common layers define interfaces/workflows; vendor trees implement differences.
Each vendor NVL model owns its full powershelf adaptation independently.
Source uses `nodetools_runtime/oem/vendors/<vendor>/generic|hgx|nvl`; NVL model
directories contain `compute_tray`, `nvswitch_tray` and `powershelf`.
`docs/hardware/<vendor>/<family>/<model>/` colocates BIOS and Redfish evidence.
Follow the [v1.5 adaptation standard](docs/BMC-ADAPTATION-STANDARD.en.md).


See [`docs/DEVELOPMENT.en.md`](docs/DEVELOPMENT.en.md) (or the Chinese
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md)) for the architecture, module
responsibilities, the collection-ladder design, and step-by-step guides for
adding a capability, an ODM, or a transport.

```sh
python3 -m pytest
```

## Bash completion and short commands

Run `./nodetools completion install` once, then load it in the current Bash:

```bash
source ~/.local/share/nodetools/completion.bash
```

Future Bash login shells load it from `~/.profile`. Tab completes subcommands,
actions, options, inventory nodes/groups and file paths. No device is queried.

```bash
./nodetools inventory import hosts.list passwd.sh
./nodetools inventory show
./nodepower HGX001
./nodefan HGX001
./nodetemp HGX001
./nodebmc HGX001
./nodefw HGX001
```

Import accepts any credential filename, including `password.sh`. An optional
third positional argument selects another output file. It writes both host and
credential data atomically; no empty target file or confirmation flag is needed.

HPE ProLiant DL380 Gen11 (iLO 6 v1.80) has independent samples and read-only
acceptance. See [inventory.example.ini](inventory.example.ini) and
[capability boundaries](docs/SUPPORTED_PLATFORMS.md). HTTP/HTTPS media mount,
readback, eject and cleanup passed independent hardware acceptance. Fan max/auto
also passed; cooling changes reset iLO on this firmware. Use --node-timeout 210
for fan changes; configuration and physical fan state are verified.

Check existing evidence before collecting. Fill only gaps affecting required capabilities; a live retest does not imply a full export. See the [developer guide](docs/DEVELOPMENT.en.md).

Aivres/KAYTUS `nodebios NODE opt --dry-run` reports adopted settings and individual exclusions. KR9288 / BIOS 04.00.07 supports known value mappings when firmware option descriptions are absent. See the [settings and SPEC sources](docs/hardware/aivres/hgx/kr9288-x3/bios-profiles/README.md).

The [AMI MegaRAC firmware adapter](nodetools_runtime/oem/vendors/ami/hgx.py) lives in the vendor tree; Redfish, IPMI and SSH communication lives in `transport/`.

## NVSwitch health and UPHY

Use NVOS inventory credentials and a switch with Python 3 and NVUE. Select hosts, `--group` or `--all`. Set `--jobs` for node concurrency. Each switch uses one SSH connection and up to four concurrent port reads.

```bash
./nvswhc sw01 --check version,health,app,link,env,partition
./nvswhc sw01 --check logs,rip --since 24h --json
./nvswhc sw01 --details --errors-only
./nvswuphy sw01 status --details --errors-only
./nvswuphy sw01 enable --dry-run
```

The default includes all checks. `logs` counts IB_TIMEOUT and HealthNG in available rotated logs using switch time. `rip` reads the kernel buffer with noninteractive sudo. Mixed versions raise a warning. Set `nvswitch_expected_apps=nmx-controller,nmx-telemetry` and `nvswitch_acp_count=144` per host to detect missing apps and trailing ports. Otherwise only discovered resources are checked.

UPHY reads each port. The default node budget is at least 300 seconds. Override with `--node-timeout` and use `--timeout` per command. Unknown ports count separately. Any non-OK result exits 1.

Omitting `--dry-run` stages only disabled ports, applies, saves and verifies. Preview lists targets only. Avoid concurrent changes after the pending diff check. Inspect failures before retrying. No automatic rollback, GPU reset or reboot occurs. Check firmware-specific follow-up requirements.

## IPMI over LAN management

`./nodebmc HOSTS ipmi` reads Redfish protocol state for nodes, groups or ranges.
On a single Dell PowerEdge XE9780, use `./nodebmc HOST ipmi --set enable`
or `./nodebmc HOST ipmi --set disable`. Review management network access first.
Only the protocol setting changes. The privilege limit stays intact and no reset runs.
Disabling blocks IPMI access. Enabling checks IPMI power status. If verification
fails, read back the setting before retrying. A failed default single-host
`nodepower` query checks Redfish for a disabled protocol.

## Dell PowerEdge XE9780

Use `nodemon node01 --gpu-details --json` for per-card GPU temperature, HBM temperature and power when iDRAC exposes HGX sensors. The default CSV reports `NA` for missing GPU power.

`nodefan node01 max` and `nodefan node01 auto` change only FanSpeedOffset and preserve ThermalProfile. Success confirms configuration readback. Check actual RPM with `nodefan node01` while fans settle. The default per-node control budget is 180 seconds. Override it with `--node-timeout`.

Legacy dell entries join compute and retain a DELL group. Run `scripts/ins-racadm.sh --check` on the management host. Use `nodebios node01 bf3-status` for NIC configuration, `nodepsu node01 policy` to read the policy and `nodepsu node01 policy --help` to list modes for that node. `nodemon node01 --psu-policy` adds policy and status columns.
A mode writes immediately to one node. `nodepsu node01 policy nm` enables PSU redundancy. `nodepsu node01 policy max --dry-run` previews the change. Removing `--dry-run` disables redundancy. See the [Dell migration table](docs/DELL-XE9780.md).
