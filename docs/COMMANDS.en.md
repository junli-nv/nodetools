# Command reference

[Quick start](../README.en.md) · [Support](SUPPORTED_PLATFORMS.md)

## Running commands

Run `./nodemacs smc-gpu01` from the repository root. Installed commands also support `nodemacs smc-gpu01` and `nodetools nodemacs smc-gpu01`. Use `-i` to specify the inventory path from another directory.

Preview sample groups offline with `./nodelist -i inventory.example.ini --by-group`. After configuring `inventory.ini`, both commands below select the two servers in the quick start. A range expands by name. A group follows inventory membership.

```bash
./nodemacs 'smc-gpu[01-02]'
./nodemacs --group smc_hgx
```

## Inventory import and selection

### Inventory sources and credentials

Import one vendor and platform per batch. Each row contains a label, hostname and BMC address. A vendor label must match `--oem`. The importer reads four assignments without executing the script. Existing addresses and manual settings are preserved. Review reported conflicts.

```text
PhysicalNode cp01 192.0.2.11
NVSwitch nvl01 192.0.2.41
PowerShelf pwr01 192.0.2.51
```

```bash
./gen_passwd.sh -o passwd.sh
# Replace placeholders in passwd.sh before importing.
./nodetools inventory import hosts.list passwd.sh inventory.generated.ini --oem smc --platform nvl --gpu gb300
./nodetools inventory show inventory.generated.ini
```

With BCM, `./gen_hosts.sh -o hosts.bcm.list` exports PhysicalNode, NVSwitch and PowerShelf. For HGX or Generic use `./gen_hosts.sh --compute-only -o hosts.bcm.list`. This queries all PhysicalNodes. Review and split the output into a `hosts.list` per vendor, platform, GPU and credential set before import. Successful export replaces the output file.

`gen_passwd.sh` creates a 0600 template without overwriting an existing file. Replace the placeholder. IPMI initially references the BMC values. Set both IPMI fields separately if needed. The importer rejects `#` and surrounding whitespace. Import creates or merges the target (default `inventory.ini`, mode 0600).

### Inventory groups and help

Use the single [inventory.example.ini](../inventory.example.ini). It includes vendor/model groups, NVL compute/switch/shelf roles, credential routing and query examples. Copy it to inventory.ini, keep the models you need and replace placeholders.
Import the host list and credentials together. Legacy SMC/AVR labels become selectable inventory groups.
Use bare ranges such as HGX[531-602] in group sections to reference hosts already defined in the inventory.

```bash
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

Use `[ibswitch]` for `ibswhc` and `ibswmon`, and `[spxswitch]` for `spxswhc` and `spxswmon`.
Split the old `[switch]` group by type and rename `ssh_user` to `os_username` in each group's `:vars`.
`ssh_host` overrides the management address in `host`. Authentication uses `os_password`, then `SSHPASS`, then SSH keys. Changing the login with `--user` skips the inventory password.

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
### Migrating an existing inventory

Keep a private backup. Rename bmc_user to bmc_username and generation to gpu. Move role-prefixed BMC credentials into group variables as bmc_username and bmc_password. Compute groups require explicit ipmi_bmc_username and ipmi_bmc_password. NVSwitch and power shelves may omit the pair. Reuse credentials only when shared. For NVL, use the rack OEM and set each group's role. Remove conflicting inline overrides. Compare ./nodelist -i candidate.ini --long with the original names, roles and addresses before replacing the file.

## Commands

For sensor and role-status commands, the prefix names the role and the suffix names the subject, as in
the legacy scripts: `node` = compute tray, `nvsw` = NVSwitch, `ps` = power shelf.
GBXX uses all three prefixes; BXX only needs `node*`.

Compute-node `nodefan` lists speeds on one line per node. Choose the `nodefan` display unit during model onboarding. RPM is the default. Declare `fan_display_unit = "%"` only for models verified to expose only PWM or percentage. Missing RPM stays NA or an explicit error even when PWM is present. Never convert PWM or percentages to RPM. `nodefan NODE --details` lists all channels including PWM as ID, name, value, unit and health. Keep zero and missing RPM readings distinct. Health checks, summaries and JSON retain all channels. Use `check` for per-fan health and `--errors-only` to show exceptions. OEM adapters handle `auto` and `max`. On Netweb, `low` and `opt` set fixed 50% and 80% PWM, respectively. Run each tool with `--help` for action descriptions. Common options are listed below.

`nodemon` CSV for all compute nodes uses TIMESTAMP,NODE,MODEL,INLET_C,POWER_W,GPU_W,FAN_MIN,FAN_MAX (°C, W, RPM). Total GPU power was verified on SMC B300 and B200 (SYS-822GS-NBRT with BMC 01.07.07.00). CSV readings round to whole numbers for all vendors. All unavailable monitor readings are NA without separate missing-value messages. Mixed batches use this header. Use nodepsu for supply details. Supports --count, --interval and --json.

In Lenovo GB300 historical sensor records, `PSU_79_W` and `PSU_84_W` are the BMC's HSC0 and HSC1 power readings. If instantaneous node power is unavailable, `POWER_NODE_W` uses the BMC's chassis power average. JSON marks it with `aggregation: average`.

```bash
./nodemon 'HGX[390,474]'
./nodemon 'HGX[390,474]' --interval 10 --count 6 --format json
```

For single-phase PSUs that report only current, supply the site voltage and power factor. Replace the example values with those of your feed.

```bash
./nodemon HGX390 --psu-voltage 230 --psu-power-factor 0.95
```

You can also set `psu_input_volts` and `psu_input_power_factor` as host or group variables in the inventory. CLI flags override the inventory. Measured voltage and power factor take precedence.


PSU output defaults to `ID,Health,Reading`. Use `nodepsu aivres01 --details` for name, manufacturer, model, firmware, health, input watts and output watts. Missing fields appear as `NA`.
Ctrl-C exits read-only sensor queries immediately with status 130.

```
# sensors
nodefan  <noderange> [status|check|auto|max|low|opt]
nodepsu  <noderange> [status|check] [--details]
nodepsu  <noderange> policy [MODE] [--dry-run]
nodetemp <noderange>
nodemon  <noderange> [--count N] [--interval SEC] [--format csv|json|text]
nodemon  <node> {trace|history|average}
nodeinlet <noderange> [check] [--target C] [--tolerance D]
nvswpsu  <noderange> [status|check]
nvswtemp <noderange>
psfan    <noderange> [status|check|auto|max]
pspsu    <noderange> [status|check]
pstemp   <noderange>

# info
nodepower    <noderange> [status|on|off|shutdown|cycle|reset|reseat]
nodeeventlog <noderange> [status|bmc|hmc|alarm|clear]
nodeinventory <noderange>
nvswpower    <noderange> [status|on|off|cycle]
nvsweventlog <noderange> [status|bmc|clear]
nvswinventory <noderange>
pspower      <noderange> [status|on|off|cycle|reset|reseat]
pseventlog   <noderange> [status|clear]
psinventory  <noderange>

# boot (compute only)
nodeboot      <noderange> {pxe|disk|bios|cdrom|clear} [--backend ipmi|redfish] [--mode auto|uefi|legacy] [--persistent]
nodebootorder <noderange>
nodenetboot   <noderange> [list|status|pxe]
nodenetboot   <noderange> prefer <NIC selector> [--family ipv4|ipv6|all] [--dry-run]
nodemacs      <noderange>
nodebios      <noderange> [status|pending|base|opt|jobs|apply|bf3-status|bf3]
nodebios      <noderange> --set KEY=VALUE [--set KEY=VALUE ...]
nodevm        <noderange> [status|enable|umount|eject|stop|media|lic] [URL]
nodevm        <noderange> {mount|insert|diagnose} URL

# console (compute only)
nodeconsole   <noderange> [open|close]        # SOL serial console

# general
nodelist [selector] [--long | --by-group]
nodeping [selector] [--long] [--ping-timeout S]
nodetools scan <host> [<host> ...] [--timeout S] [--clear]
nodetools inventory import HOSTS_LIST PASSWD_FILE [INVENTORY] --oem OEM --platform PLATFORM [--gpu GPU]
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

These commands provide consistent power, event-log and firmware entrypoints. OEM adapters own vendor protocols:

* **power** — `nodepower` defaults to IPMI. `shutdown` requests a graceful OS shutdown (IPMI `soft` / Redfish `GracefulShutdown`); `off` requests forced power-off. Use `--backend redfish` to select Redfish. `reseat` uses the vendor adapter. Scoped or shared BMCs require Redfish for ordinary writes.
  Dell XE9780 `nodepower <node> reseat` requests a Virtual AC Cycle only when the host is off and leaves it off. iDRAC may disconnect. Verify the outcome before retrying.
  Lenovo HGX uses OneCLI for an AC cycle. Run nodetools_runtime/oem/vendors/lenovo/hgx/ins-onecli.sh --check on the management host. Use --install [ARCHIVE] for the official Linux x86_64 5.5.0 tarball under /opt/lenovo/onecli. PATH takes precedence. BMC credentials are visible to users with access to process arguments. Verify power state before retrying. This migration compared the previously validated implementation with offline regressions; it adds no new hardware write record.

  IPMI status reads retry transient communication failures at most twice within the existing request timeout and node deadline. Authentication/privilege errors and power writes are not retried. Explicit IPMI does not switch protocols. Compare with `./nodepower 'HGX[390-443]' status --backend redfish`; legacy `nodepower.avr` status also uses Redfish.
  `nvswpower`/`pspower` are NVIDIA-only
  infrastructure, using the Redfish reset (`Systems/System_0`
  `ComputerSystem.Reset`) by default.
  Legacy `compal/nvswpower.cpl` and `netweb/nvswpower.nw` target HGX. Use
  `nodepower NODE ACTION --backend redfish` for `Systems/Self` and `Systems/System_0`,
  respectively. Compal `nodepower NODE reseat` retains `FullPowerCycle`.
  Those legacy files do not establish NVL support.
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

These commands target compute nodes. Available actions depend on the model and firmware.

* **boot** — `nodeboot` defaults to IPMI for the next boot and requires an explicit action. Use `--backend redfish` for a Redfish `Once` override. Writes to a configured `system_id` or a shared BMC require Redfish. The command reports failures for the selected backend.
  After mounting an ISO on Dell XE9780, run nodeboot NODE cdrom. It selects iDRAC VCD-DVD once and verifies BootOrder. Explicit backends retain their standard behavior.
  For `pxe`, `disk` and `cdrom`, `--mode auto` (default) preserves the vendor workflow. Force a mode with `nodeboot smc01 pxe --mode uefi` or `nodeboot smc01 disk --mode legacy`. For Dell XE9780, forcing a mode bypasses automatic iDRAC virtual CD selection. Use `nodeboot dell01 cdrom --mode uefi --backend redfish` for a standard Redfish CD override. The mode applies only to the override, including `--persistent`. It leaves the permanent BIOS boot mode unchanged. `bios` and `clear` reject forced modes.
  In automatic mode, IPMI uses `options=efiboot` for `pxe`, `disk` and `cdrom` only when the node or its OEM adapter identifies UEFI mode. Legacy and unknown modes omit the option. `bios` always uses `chassis bootdev bios` without the EFI flag (`80 18`). After each successful write, `bootparam get 5` verifies validity, one-time scope, boot mode and target. If verification fails, inspect the BMC before rebooting. Confirm the actual boot destination on the console.
  Redfish selects `Once` and `BiosSetup` independently of IPMI. Supermicro SYS-822GS-NB3RT also sets `BootSourceOverrideMode` to `Legacy` for this request only. The permanent UEFI configuration stays unchanged.
  With --backend redfish, add --persistent to pxe, disk or cdrom for a continuous override. Run nodeboot NODE clear --backend redfish to cancel a continuous or unused one-time override. BIOS setup is one-time only. BootOrder is preserved and no reboot is requested.
* **bootorder** — `nodebootorder`: reads `BootOptions` and
  `Systems/<id>`'s `Boot/BootOrder`, printing `Id`/`DisplayName`/
  `UefiDevicePath` per entry.
* **netboot** — `nodenetboot` lists PXE entries by default and with `status`. `prefer` sets persistent priority by adapter attributes. On KAYTUS KR9288, `status` shows both active and pending PXE order.
* **macs** — `nodemacs smc01` lists interfaces in vendor order, including down links and management interfaces when reported by the BMC. Fields vary by model.
* **bios** — Compare active settings (`nodebios smc01 status`) with staged values (`nodebios smc01 pending`). On supported CPUs, `nodebios smc01 opt` stages the CPU preset without rebooting. Use `nodebios HOST --set KEY=VALUE` for individual settings. Repeat `--set` for additional keys.
  Check restart behavior before applying `base`. Some Aivres models can restart immediately. On Dell XE9780, `jobs` lists configuration jobs and `apply` schedules staged changes without rebooting.
* **vm** — Check `nodevm HOST status` before mounting. `nodevm smc01 diagnose URL` checks HTTP/HTTPS access without mounting the image. Use `nodevm HOST mount URL` to attach it. Writes require explicit adapter support. NVIDIA NVL/AMI (discovers
  `BMC_ID`/VMI dynamically, uses `AMIVirtualMedia.EnableRMedia` +
  `VirtualMedia.InsertMedia`); Compal/Netweb/Aivres/SMC/Dell implement their
  own (Dell goes through `racadm remoteimage`). `image` accepts `smb://`
  (Compal/Netweb/GBXX), `http://` (SMC/Dell) or `nfs://` (Aivres);
  `--vm-user`/`--vm-password` override the SMB credentials.
  For a single HPE DL380 Gen11 optical image, run `nodevm dl380 eject`. HPE has no stop action.
  `mount URL` runs the OEM's complete workflow. `insert URL` is an alias.
  AMI, Compal, Netweb and Dell enable remote media before inserting it.
  Aivres mounts the NFS directory and inserts the supplied ISO. Its `eject`
  also requires the ISO URL. SMC inserts directly. Use `status` to inspect media.
  Compal supports an explicit `stop [URL]` through its stop-media endpoint if
  normal eject fails. Netweb `stop [URL]` uses standard eject and matches the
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
| `--help` / `--help-zh` | Show concise help in English or Chinese. |
| `--help-full` / `--help-full-zh` | Show full help for the current command, including common options hidden in concise help. |
| `-x`, `--debug` | Backend, endpoint, username and status on stderr. When stderr is a terminal, copy from `curl` onward to replay Redfish requests with the BMC password. Terminal recordings and shell history may retain it. Redirected stderr and IPMI traces omit passwords. |

## Inventory

Set `oem` to the system vendor. Set `platform` to `generic`, `hgx` or `nvl`. Generic and HGX default to compute. NVL requires `role=compute`, `role=nvswitch` or `role=powershelf`. Names are arbitrary. Host settings override group settings, which override `[all:vars]`.

The optional `gpu` field is recommended. It accepts `b300`, `l20`, `rtx` or a custom label. Only `platform` sets the architecture. A registered `oem + platform + gpu` combination selects a dedicated implementation. Other combinations use the family fallback. For Dell XE9780 use `oem=dell`, `platform=hgx`, `gpu=b300`. Import accepts `--gpu b300`. Omit `system_model`, `generation` and `product_vendor` from inventory.


Compute nodes require explicit Redfish and IPMI credentials, even when identical. NVSwitch and power shelves may omit both IPMI fields; otherwise provide the pair. NVOS/OS SSH uses separate `os_user` and `os_password`. Rename `bmc_user` to `bmc_username` and `generation` to `gpu`; remove `system_model`, `model` and `product_vendor`. For NVL keep `platform=nvl`, the system vendor in `oem` and an explicit `role`. Back up the original and validate a separate candidate before switching. The following example supplies compute-group credentials.

```ini
[compute:vars]
bmc_username=root
bmc_password=CHANGE_ME
ipmi_bmc_username=root
ipmi_bmc_password=CHANGE_ME
```

`system_id` selects the power system, `manager_id` selects the log manager, and
`chassis_id` scopes chassis and sensor queries; powershelf `nodefru` also prioritizes the explicitly selected chassis serial number. Firmware inventory is BMC-wide.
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

`nodeping --long` and `nodeping --json` print each result as the host finishes. The default summary waits for all hosts.

For `nodeping`, `--timeout` is an alias for `--ping-timeout`. Switch checks and monitoring apply `--timeout` per switch per round. `redfish dump` accepts `--node-timeout` as an alias for `--seconds`. `nodeconsole --timeout` bounds SOL deactivation requests. Firmware uploads use vendor-specific timeouts.

Use `redfish_timeout` for response reads and `redfish_connect_timeout` for
connection establishment, both in seconds. Set global values in
`[nodehealth:defaults]`, then override them in `[group:vars]` or on a host line.
The read default is 8 seconds, with an existing inventory `timeout` as a fallback.
Connection setup defaults to 3 seconds and is capped by the read timeout.
An explicit `--timeout` overrides `redfish_timeout`. `node_timeout` still limits the whole node.

`inventory.ini` contains real addresses/credentials and is git-ignored.

Inventory commands list firmware by default. Select a view for hardware identifiers, GPU serial numbers, or BMC tasks.

```sh
./nodeinventory HGX390 --details
./nodeinventory HGX390 --gpu
./nodeinventory HGX390 --tasks
```

Use `nodefw show NODE` for firmware versions. `nodeinventory NODE` retains its existing output format and its `--details`, `--gpu`, and `--tasks` views. DGX `--sensors` exports complete MetricReports, excluding `NvidiaNMMetrics_0` as in the legacy implementation.

DGX B300 (Xeon 6776P, BIOS 01.00.08) accepts writable registry enumerations.
`./nodebios dgx-02 --set PctEnable=Disable` stages only the PCT switch and reads it back.
Check `./nodebios dgx-02 pending | grep PctEnable`. This view can include unchanged attributes.
Reboot separately and check `./nodebios dgx-02 status | grep PctEnable`. Set `PctEnable=Enable` to restore it.
Conflicting staged values are protected. `--set` has no dry run. `base` and `opt` remain preview-only.
DGX B300 `base --dry-run` targets PCT off, VMX off, NUMA on and virtual NUMA off. `opt --dry-run` targets PCT on. Both compare Redfish values. Verify conflicting readings in Linux before retrying.

On Supermicro and Aivres/KAYTUS, `nodebios NODE --set KEY=VALUE` stages
a pending BIOS setting. Use `Group.Attribute=value` for nested KR9288 settings.
Check attribute names and types with `nodebios NODE`. Schedule the reboot separately.

SMC HGX `opt` selects a candidate Intel profile by BIOS capability, without a
model whitelist. All five target attributes and their firmware values must be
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
Intel disables SNC and VMX and enables NUMA. AMD uses NPS1 with SVM and L3 NUMA splitting disabled.
Only Intel KR9288-X3-A0-F0-01 with BIOS 04.00.07 targets Hardware Prefetcher Enabled and KTI Prefetch Auto.
Other layouts retain both values. Unsupported optional settings are reported and skipped.
Review pending values before rebooting. Manual changes use a separate invocation of `--set`.
See the [developer guide](DEVELOPMENT.en.md#aivres--kaytus-bios-opt) for validation scope.
See [sources and gaps](hardware/aivres/hgx/kr9288-x3/bios-profiles/README.md).

### Network boot priority by adapter

```bash
./nodenetboot smc01 list --type cx7
./nodebootorder smc01
./nodenetboot smc01 prefer --type cx7 --port 2 --dry-run
```

### Dell XE9780

Run `nodenetboot NODE list` first. For example, `nodenetboot NODE prefer --slot 6 --dry-run` previews all matching IPv4 ports in physical order. Use the actual slot. Preview with `./nodenetboot dell01,dell02 prefer --slot 6 --dry-run`. Without `--dry-run`, a failed preflight blocks the batch. Execution errors do not roll back other nodes. Intel BIOS presets check registry support and reject unrelated pending settings. A port filter narrows the selection. Unselected entries retain their order.

Stage BIOS changes with `nodebios NODE base` or `opt` after previewing them. Review `nodebios NODE pending` and `nodebios NODE apply --dry-run`. For BIOS alone use `nodebios NODE apply`. If Settings differs from Current, verify the entire list before supplying `--boot-order` with the exact comma-separated Settings identifiers. A stale Settings list can undo the working order. Check `nodebios NODE jobs`. Scheduling requires RACADM and never reboots. Verify BIOS, UEFI BootCurrent and BootOrder after a separately planned reboot.

See the [Dell user guide in Chinese](../userguide/DELL-XE9780.md). Preview each XE9780 with `./nodebios dell01,dell02 apply --dry-run` before `./nodebios dell01,dell02 apply --jobs 64`. Concurrency defaults to inventory jobs or 18. Duplicate BMC addresses are skipped with errors. A failed node leaves other jobs intact and causes a nonzero batch exit. Check jobs per host before retrying. No reboot is requested.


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

`nodetask` reads Redfish task state and progress. `nodebmc` shows BMC information by default. `time` reads the clock and `time --set` writes it on supported Redfish Managers. `reset` restarts the management controller. Clock changes and BMC resets require one node. IPMI changes accept node ranges. `nodefru` reads the system serial, with the primary IPMI FRU product serial as fallback.

On Dell XE9780, preview a pending job cancellation with nodetask dell01 JID_123456 cancel --dry-run. Remove --dry-run to cancel. Cancelling a BIOS job may discard pending settings.

Dell XE9780 only. Preview the entire queue with `nodetask dell01 --clear-all --dry-run`. Only after reviewing every job, run `nodetask dell01 --clear-all --force` on one node. Requires RACADM. Running jobs and history can be lost. Wait 120 seconds and repeat the preview before submitting new jobs.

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

### Restored HGX workflows

The OEM scope follows the validated legacy implementation. See the [migration map](OEM-CROSSWALK.md#hgx-current).

| Capability | Command and behavior |
| --- | --- |
| Aivres alarms | `nodeeventlog NODE alarm` reads `LogServices/Alarms/Entries`. |
| Compal logs | Default `nodeeventlog NODE` exports full Web SEL; `bmc` reads Redfish SEL and `hmc` reads DecodedLog. |
| Dell BF3 NIC mode | `nodebios NODE bf3-status` reads settings; `bf3 --dry-run` previews; `bf3` disables Offload Engine and creates a job for each NIC. |
| Lenovo BF3 ports | `bf3-status` reads six settings; `bf3 --dry-run` previews; `bf3` stages both Slot2 ports. |
| DGX metrics | `nodeinventory NODE --sensors`. |
| Explicit controller reset | `nodebmc NODE reset --manager-id HGX_BMC --reset-type ForceRestart` requires that Manager to advertise the action. |

Check staging, jobs and activation separately. Schedule reboots separately.

Use `nodebmc NODE account OPERATION ACCOUNT VALUE` for direct BMC access.
`nodeos NODE bmc ...` remains the OS-based interface.

| HGX OEM | Operations | Protocol |
| --- | --- | --- |
| SMC | `list`, `add USER PASSWORD`, `delete USER`, `check USER PASSWORD` | AccountService; create Administrator with Redfish/IPMI access. |
| Aivres/KAYTUS | Same | Redfish listing; IPMI channel 1 account, privileges and SOL. |
| Lenovo | `list`, `add USER PASSWORD`, `check USER PASSWORD` | OneCLI with four access protocols and IPMI verification; no host OS dependency. |
| Dell | `list [ID]`, `role ACCOUNT [Administrator]`, `password ACCOUNT PASSWORD` | Username or ID. Administrator includes IPMI admin and SOL without enabling disabled accounts. Even unchanged passwords are submitted once. IPMI may fail after Redfish succeeds. Inventory stays unchanged. Arguments may appear in shell history and process listings. |
| DGX | `list`, `add USER PASSWORD`, `password USER PASSWORD`, `check USER PASSWORD` | Redfish; retain the legacy Operator role for new accounts. |

```bash
./nodebmc smc01 account list
./nodebmc smc01 account add operator 'NEW_PASSWORD'
./nodebmc smc01 account check operator 'NEW_PASSWORD'
./nodebmc smc01 account delete operator
./nodebmc dell01 account list
./nodebmc dell01 account role root Administrator
./nodebmc dell01 account password root 'NEW_PASSWORD'
```

Supply passwords explicitly and replace placeholders. Account reads and writes accept node ranges, e.g. `./nodebmc "$NODELIST" account role root Administrator`. Concurrency uses `--jobs N`, then the inventory jobs value, then 18. Batch writes reject duplicate BMC addresses. Failures report completed steps; inspect state before retrying.

DGX B100/B200 firmware updates use `nvfwupd`, with separate official HGX/motherboard packages
and JSON configurations. `check` performs preflight; `update` runs the updater.
Verify installed versions and arrange activation separately.

```bash
./nodefw dgx01 check hgx gpu-tray.fwpkg --config gpu-tray.json
./nodefw dgx01 update hgx gpu-tray.fwpkg --config gpu-tray.json
./nodefw dgx01 check mb motherboard.fwpkg --config motherboard.json
./nodefw dgx01 update mb motherboard.fwpkg --config motherboard.json
```

### IPMI fan presets

HGX and NVL OEM adapters own raw parameters, command order and readback steps.
AMI, BYD, Compal, Gigabyte, Netweb and DGX maintain separate profiles.
SMC, Aivres, Lenovo and Dell retain their own control workflows.
Common code handles preview, budgets and transport execution.
NVIDIA NVL, Wistron NVL and Lenovo GB300 also maintain their profiles in their own adapters.
The repository no longer ships a central `fan-profiles.ini`. Explicit `--fan-profiles FILE`
still loads local model profiles, with defaults `ipmi_timeout=8` and `ipmi_retries=1`.
File defaults and individual profiles can override them.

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

### Host and BMC MAC addresses

`nodemacs NODE` displays NIC/port MAC records in the OEM format, including BMC interfaces in the original default scope. Preserve device order without sorting, deduplication or Up/Down filtering. SMC retains ID, name, description, MAC, link and speed. Aivres/KAYTUS retains BDF, VendorId, MAC, link, speed, model, slot and network type, with management-specific fields. Each OEM owns its query and format.

DGX B300 nodemacs reads only host and BMC EthernetInterfaces. Host rows contain ID, MAC and UEFI path. BMC rows contain ID and permanent MAC. Virtual and disconnected interfaces remain visible. The command skips InfiniBand and PCIe queries.

Wistron GB300 nodemacs reads Redfish BootOptions and Manager EthernetInterfaces in device order. It reports NA for an unreported MAC and never queries the host OS.

```bash
./nodemacs smc-gpu02
./nodemacs 'HGX[390-394]'
```

Dell XE9780 uses five CSV fields: interface ID, MAC, UEFI path, link and speed, quoting paths that contain commas. SMC GB300 emits `OS,boot ID,MAC,PCI label,display name,UEFI path` in BootOptions order followed by `BMC,interface ID,MAC` in Manager order, including down and USB interfaces. Use `nodebootorder` for active order, names and paths. No OS login is needed.

### Gigabyte B300 and GB300 fans

| Scope | Inventory | Source |
| --- | --- | --- |
| B300 HGX | `oem=gigabyte platform=hgx gpu=b300` | Gigabyte RD procedure supplied by the operator. |
| GB300 compute tray | `oem=gigabyte platform=nvl gpu=gb300 role=compute` | Legacy fan implementation with scope corrected by the operator; other compute behavior reuses NVIDIA NVL. |

Each platform owns its profile. The current auto/max bytes match: decimal `64` is `0x40`,
and Duty `0xff` selects full speed. `max` leaves all BMC fans in manual full-speed mode.
Run `auto` explicitly to restore FSC control.

```bash
./nodefan giga-b300-01 max --dry-run
./nodefan giga-b300-01 max
./nodefan giga-b300-01 auto
./nodefan giga-gb300-01 max --dry-run
./nodefan giga-gb300-01 max
./nodefan giga-gb300-01 auto
```

Auto: `raw 0x2e 0x10 0x0a 0x3c 0 64 0 0 0`.
Max: `raw 0x2e 0x10 0x0a 0x3c 0 64 1 0xff 0xff`.
The vendor defines manual Duty as `0x00`–`0xff`; the CLI retains auto/max.
The B300 procedure supplies no server model or firmware version; this change uses offline regression.
Preserve the original GB300 fan validation scope. Reusing compute code adds no hardware certification.
Other Gigabyte HGX models and GB200 do not inherit these fan writes.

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
required resources. If a required resource is absent, fails, returns invalid data
or has incomplete collection pages, the command saves a partial snapshot,
reports each affected URI and reason, and exits with status 1. The snapshot
lists required paths in capture.required_paths and failures in capture.required_failures.
Optional misses do not change the exit status. A budget limit can leave a partial
snapshot even when all required resources were collected.

Offline replay uses the snapshot alone and distinguishes
observed HTTP 404s, transport failures, and uncaptured paths. IPMI, NVOS,
and write operations still require hardware validation.

Capture masks common credential fields, serial numbers, and addresses while
preserving resource IDs and OEM structure. Review vendor-specific fields and
resource IDs for site information before sharing a snapshot.
## Bash completion and short commands

Run `./nodetools completion install` once, then load it in the current Bash:

```bash
source ~/.local/share/nodetools/completion.bash
```

Future Bash login shells load it from `~/.profile`. Tab completes subcommands,
actions, options, inventory nodes/groups and file paths. No device is queried.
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
For a Dell XE9780 batch, use `./nodebmc "$NODELIST" ipmi --set enable --jobs 100`. Without `--jobs`, the inventory jobs value applies, defaulting to 18. On one host, use `./nodebmc HOST ipmi --set enable`
or `./nodebmc HOST ipmi --set disable`. Review management network access first.
Only the protocol setting changes. The privilege limit stays intact and no reset runs.
Disabling blocks IPMI access. Enabling checks IPMI power status. If verification
fails, read back the setting before retrying. A failed default single-host
`nodepower` query checks Redfish for a disabled protocol.

## Dell PowerEdge XE9780

Use `nodemon node01 --gpu-details --json` for per-card GPU temperature, HBM temperature and power when iDRAC exposes HGX sensors. The default CSV reports `NA` for missing GPU power.

`nodefan node01 max` and `nodefan node01 auto` change only FanSpeedOffset and preserve ThermalProfile. Success confirms configuration readback. Check actual RPM with `nodefan node01` while fans settle. The default per-node control budget is 180 seconds. Override it with `--node-timeout`.

Legacy dell entries join compute and retain a DELL group. Run `nodetools_runtime/oem/vendors/dell/hgx/ins-racadm.sh --check` on the management host. Use `nodebios node01 bf3-status` for NIC configuration, `nodepsu node01 policy` to read the policy and `nodepsu node01 policy --help` to list modes for that node. `nodemon node01 --psu-policy` adds policy and status columns.
A mode writes immediately to one node. `nodepsu node01 policy nm` enables PSU redundancy. `nodepsu node01 policy max --dry-run` previews the change. Removing `--dry-run` disables redundancy. See the [Dell migration table](DELL-XE9780.md).

On Aivres/KAYTUS, nodevm status can display readable standard slots while explicitly reporting an unavailable OEM service. Missing insertion state is NA. Mounting requires a separate service and slot readiness check.

### Virtual media network diagnosis

`nodevm NODE diagnose URL` reads HTTP/HTTPS media-service and server reply-path information.
`--capture SECONDS` observes connection headers without mounting; use `--client-ip IP --ingress IFACE`
for existing observations. Temporary route, verification and rollback suggestions are printed only.
See [media networking](VIRTUAL-MEDIA-NETWORK.en.md) for usage, limits and the verified SMC incident.

### nodeinventory NODE --gpu-identity

Show GPU ID, serial, UUID and part number in firmware order. Missing values appear as -. The --gpu view is unchanged.

### DGX B300 nodevm

DGX B300 BMC 01.01.44 supports read-only NFS ISO images. Replace the example IP with a server reachable from the BMC. Record the initial state. Mount or insert automatically enables Remote Media and selects an empty CD. With multiple images, specify the exact URL for eject or umount. Stop disables the entire service. Run it only if the service was initially disabled and all slots are empty. Mount and eject default to a 60-second node budget. Explicit timeouts take precedence. On failure inspect status and BMC tasks before cleanup or retry.

```bash
image=nfs://192.0.2.5/iso/probe.iso
./nodevm dgx-02 status
./nodevm dgx-02 mount "$image"
./nodevm dgx-02 status
./nodevm dgx-02 eject
./nodevm dgx-02 status
./nodevm dgx-02 stop
```

## Run commands from any directory

Add the first line to `~/.profile`, adjusting the installation path. Log in again and run `nodelist`.

```bash
export PATH="/home/cmsupport/workspace/nodetools:$PATH"
nodelist
```

Inventory reads prefer an explicit file, then `NODETOOLS_INVENTORY`, then `inventory.ini` in the nodetools root. A missing explicit file raises an error. To specify a fixed inventory, add this line to `~/.profile`.

```bash
export NODETOOLS_INVENTORY=/home/cmsupport/workspace/nodetools/inventory.ini
```

`inventory import` still defaults to writing in the working directory.
