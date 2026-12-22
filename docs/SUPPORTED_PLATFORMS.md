# Inventory platform and generation support

Run `./nodetools inventory platforms` without an inventory or BMC connection.
Filter with `--platform generic` or `--oem hpe`; use `--examples` for ready-to-copy
configuration sections and `--json` for structured records.

[Documentation index](README.md) · [Inventory example](../inventory.example.ini) · [GB300 validation history](NVL-VALIDATION.md)

Component supplier rows are not standalone NVL system products. Product ownership and earlier role validation are recorded separately. The catalog uses generation as evidence metadata. In inventory set oem to the system vendor and platform to generic, hgx or nvl. For NVL also specify role. See [routing and fallback coverage](NVL-VALIDATION.en.md).
`unknown` means discovery. `adapter_only` means code exists, without model certification.
`hardware_verified` covers only the listed model, firmware and read capabilities, not writes.

<!-- Generated from: ./nodetools inventory platforms --json -->
| platform | oem | role | generation | model | firmware | status | verified reads |
| --- | --- | --- | --- | --- | --- | --- | --- |
| generic | hpe | compute | gen10plus | ProLiant DL325 Gen10 Plus | - | adapter_only |  |
| generic | hpe | compute | gen10plus | ProLiant DL325 Gen10 Plus | iLO 5 v2.96 | hardware_verified | fan,inlet,macs,monitor,power,psu,temp |
| generic | hpe | compute | gen11 | ProLiant DL380 Gen11 | - | adapter_only |  |
| generic | hpe | compute | gen11 | ProLiant DL380 Gen11 | iLO 6 v1.80 | hardware_verified | bootorder,fan,inlet,macs,monitor,power,psu,temp,vm |
| hgx | aivres | compute | unknown | * | - | adapter_only |  |
| hgx | ami | compute | unknown | * | - | adapter_only |  |
| hgx | byd | compute | unknown | * | - | adapter_only |  |
| hgx | cisco | compute | unknown | * | - | adapter_only |  |
| hgx | compal | compute | unknown | * | - | adapter_only |  |
| hgx | dell | compute | b300 | PowerEdge XE9780 | 1.30.60.52 | hardware_verified | bios,bootorder,fan,inlet,macs,monitor,netboot,psu,temp,vm |
| hgx | dell | compute | unknown | * | - | adapter_only |  |
| hgx | dgx | compute | b200 | * | - | adapter_only |  |
| hgx | dgx | compute | b300 | * | - | adapter_only |  |
| hgx | dgx | compute | unknown | * | - | adapter_only |  |
| hgx | gigabyte | compute | b300 | * | - | adapter_only |  |
| hgx | gigabyte | compute | unknown | * | - | adapter_only |  |
| hgx | hpe | compute | unknown | * | - | adapter_only |  |
| hgx | kaytus | compute | b300 | KR9288-X3-A0-F0-01 | 2.03.ee | hardware_verified | fan,inlet,macs,monitor,psu,temp |
| hgx | kaytus | compute | b300 | KR9288-X3-A0-F0-01 | 2.03.ef | hardware_verified | fan,inlet,macs,monitor,psu,temp |
| hgx | lenovo | compute | unknown | * | - | adapter_only |  |
| hgx | netweb | compute | unknown | * | - | adapter_only |  |
| hgx | nvidia | compute | b300 | DGXB300 | 01.01.44 | hardware_verified | fan,inlet,psu |
| hgx | smc | compute | b200 | SYS-822GS-NBRT | 01.07.07.00 | hardware_verified | fan,inlet,monitor,psu,temp |
| hgx | smc | compute | b300 | SYS-822GS-NB3RT | 01.07.04.00 | hardware_verified | fan,inlet,macs,monitor,psu,temp |
| hgx | smc | compute | b300 | SYS-822GS-NB3RT | 01.12.02.03 | hardware_verified | fan,inlet,macs,monitor,psu,temp |
| hgx | smc | compute | b300 | SYS-822GS-NB3RT | 01.12.05.00 | hardware_verified | fan,inlet,macs,monitor,psu,temp |
| hgx | smc | compute | unknown | * | - | adapter_only |  |
| nvl | aivres | compute | unknown | * | - | adapter_only |  |
| nvl | dell | compute | unknown | * | - | adapter_only |  |
| nvl | delta | powershelf | gb300 | * | - | adapter_only |  |
| nvl | delta | powershelf | gb300 | NVIDIA_PMC | 3.1.6 | hardware_verified | eventlog,fan,inventory,power,psu,temp |
| nvl | delta | powershelf | unknown | * | - | adapter_only |  |
| nvl | flex | powershelf | unknown | * | - | adapter_only |  |
| nvl | gigabyte | compute | gb300 | * | - | adapter_only |  |
| nvl | hpe | compute | gb200 | * | - | adapter_only |  |
| nvl | hpe | compute | gb300 | * | - | adapter_only |  |
| nvl | inventec | compute | unknown | * | - | adapter_only |  |
| nvl | kaytus | compute | unknown | * | - | adapter_only |  |
| nvl | lenovo | compute | gb300 | * | - | adapter_only |  |
| nvl | lenovo | nvswitch | gb300 | * | - | adapter_only |  |
| nvl | lenovo | powershelf | gb300 | * | - | adapter_only |  |
| nvl | liteon | powershelf | gb300 | PF-1333-7RB | r1.3.9 | hardware_verified | fan,psu,temp |
| nvl | liteon | powershelf | gb300 | PF-1333-9RB | r1.3.9 | hardware_verified | fan,psu,temp |
| nvl | liteon | powershelf | unknown | * | - | adapter_only |  |
| nvl | megmeet | powershelf | unknown | * | - | adapter_only |  |
| nvl | nvidia | nvswitch | gb300 | * | - | adapter_only |  |
| nvl | nvidia | nvswitch | gb300 | N5500_LD | 88.0002.1961 | hardware_verified | psu,temp |
| nvl | nvidia | nvswitch | gb300 | N5500_LD | 88.0002.1962 | hardware_verified | psu,temp |
| nvl | nvidia | compute | unknown | * | - | adapter_only |  |
| nvl | smc | compute | gb300 | * | - | adapter_only |  |
| nvl | smc | nvswitch | gb300 | * | - | adapter_only |  |
| nvl | smc | powershelf | gb300 | * | - | adapter_only |  |
| nvl | smc | compute | gb300 | GB NVL | 70.02.02.01 | hardware_verified | fan,firmware,inlet,monitor,psu,temp |
| nvl | smc | compute | unknown | * | - | adapter_only |  |
| nvl | wistron | compute | gb300 | * | - | adapter_only |  |
| nvl | wistron | nvswitch | gb300 | * | - | adapter_only |  |
| nvl | wistron | powershelf | gb300 | * | - | adapter_only |  |
| nvl | wistron | compute | gb300 | GB300 Bianca PDB | 01.05.26.0305 | hardware_verified | eventlog,fan,inlet,inventory,macs,monitor,psu,temp |
| nvl | wistron | compute | unknown | * | - | adapter_only |  |
| nvl | wiwynn | compute | unknown | * | - | adapter_only |  |

<a id="hpe-dl325"></a>

## HPE DL325 Gen10 Plus / iLO 5 v2.96

The independent adapter is `oem/vendors/hpe/generic/models.py`; samples are under
`docs/hardware/hpe/generic/proliant-dl325-gen10-plus/redfish-archives/`. See `inventory.example.ini`.
Read the actual model from BMC identity; inventory rejects `model` and `system_model`. Set `oem` and `platform` as in the example.

Observed: 8 fan Percent readings (not RPM), 2 PSU output-watt readings with input voltage,
35 temperatures preserving Absent states and zero values, one inlet, one system power
state, and two physical Ethernet MACs. Sensors and power use one GET each; MACs use two.
Current BIOS values, boot order and virtual-media status also passed actual CLI reads.

`nodeos srv01 bmc adduser USER PASSWORD` needs OS SSH and root or passwordless sudo.
HPE `(Empty User)` slots are recognized. This model does not auto-configure SOL.
Deletion first revokes local IPMI access, then uses a separate BMC administrator from
inventory to delete the exact iLO username and confirm absence. The authenticated
management account is protected. Temporary creation, authenticated Redfish login,
deletion and absence checks passed. Existing accounts were preserved.
Other platforms can use `--no-sol` for account-only provisioning.

Only one physical sample was provided. A 205-node mocked batch at jobs=200 exercises
fan/PSU completeness, failure isolation and transport closure; this is not physical
cluster acceptance. Other models, firmware and power/BIOS/firmware/SOL writes remain
unverified. Per-PSU input watts were not exposed by the observed resources.
No whole-platform or all-capability certification is claimed.

Single-sample nodemon also passed: whole-node watts and inlet are reported; PSU input watts stay explicitly null.

<a id="hpe-dl380"></a>

### HPE ProLiant DL380 Gen11 — independently accepted capabilities

Independently sampled on iLO 6 v1.80 / U54 v3.00. Configure
`platform=generic` and `oem=hpe` as in [inventory.example.ini](../inventory.example.ini).
The model comes from device identity. Do not set `system_model` in inventory.
Default system, manager and chassis IDs are 1.

Verified reads: fan (6 Percent), PSU and PSU details (2 output-watt readings;
input watts unavailable), temperature (40 entries including Absent states),
inlet (1), monitor (4), power state (1), physical host MACs (6), persistent
UEFI boot order (11), VirtualMedia status (2 slots).
Each capability has an independent sanitized sample and strict production replay.
Logical GET counts are 1 for fan/PSU/temp/inlet/power, 2 for monitor/media status,
7 for MACs and 13 for boot order; peer-disconnect retries are recorded separately.

HTTP and HTTPS optical media mount/status/eject/status passed production CLI
hardware acceptance. Both tests exposed NODETOOLS_TEST to the host, preserved
other slots/boot/power, and cleaned up the media and temporary services.
HTTPS was exercised with a temporary self-signed test certificate; share
credentials and CIFS remain unverified. Eject requires the exact mounted URL.
Fan max/auto passed production CLI hardware acceptance using ThermalSubsystem:
six fans reached 100%, then returned to OptimalCooling with minimum 0 and fell
below maximum; all remained healthy. Host boot identity, boot overrides and
power state were preserved. The sampled firmware resets iLO during a cooling
mode change, temporarily interrupting BMC access. Use --node-timeout 210;
a budget below 180 seconds remaining is rejected before a state-changing write.
The request is never repeated after response loss. ResetInProgress is pending
until configuration and physical fan readback confirm the requested state.
The earlier 110-second trial was incomplete; the final separate max/auto
CLI checks passed in 96.437/86.393 seconds with this explicit budget. BIOS/boot-order/firmware/power/account/SOL writes, other firmware,
and physical multi-node scale remain unverified. Simulated paired fan/PSU bulk
tests do not certify physical cluster scale. This is per-capability acceptance,
not a model-complete certification.

DL380 Gen11 RemoteMedia preflight (iLO 6 v1.80): verifies NetworkProtocol.VirtualMedia.ProtocolEnabled and active ConfigurationSettings. Disabled attempts one enable PATCH; ResetRequired or SomePendingReset blocks InsertMedia and requests a separate iLO reset. No automatic manager/host reset. Active HTTP/HTTPS mount/readback/eject revalidated, 10 GET + 1 POST per mount. Sanitized readiness evidence and replay: tests/fixtures/hpe_dl380_vm_readiness.json; tests/test_hpe_dl380_controls.py. Other vendor readiness changes have automated coverage only; no additional hardware certification is claimed.

## Dell HGX field checks

PowerEdge XE9780, iDRAC 1.30.60.52, BIOS 1.9.16. Verified IPMI over LAN
status, Redfish and IPMI power status, fan, PSU, CPU and air temperature reads
on one system. The Dell enable operation was exercised via Redfish separately.
IPMI enable passed with SOL already enabled. Enabling both from disabled and disabling IPMI have offline coverage.

Mandatory CAP-CONSOLE passed over IPMI. IPMI SOL passed. Temporary serial-getty@ttyS0 produced the expected host login prompt. No login was attempted. Ctrl-] exited with code 0. SOL activation bitmap 0000 → 0100 → 0000 confirms release. Restored inactive/disabled and root:dialout 0660.

One standard capture includes the host and HGX resources. Direct-read certification
covers fans, PSUs, temperature, inlet, Ethernet MACs, monitoring, BIOS, boot order, PXE listing and virtual media status.
See `certified-reads.json` for the exact scope. Tests simulate missing GPU power.

Use `nodemon node01 --gpu-details --json` for per-card GPU temperature, HBM temperature and power when iDRAC exposes HGX sensors. The default CSV reports `NA` for missing GPU power.

`nodefan node01 max` and `nodefan node01 auto` change only FanSpeedOffset and preserve ThermalProfile. Success confirms configuration readback. Check actual RPM with `nodefan node01` while fans settle. The default per-node control budget is 180 seconds. Override it with `--node-timeout`.

## Refactor acceptance

下表依据仓库基线 `acf136d` 汇总已有实机证据和待验证范围。上方自动目录发布逐能力精确读取契约：`adapter_only` 表示已登记适配代码，历史实测范围见对应记录；`hardware_verified` 表示指定机型、固件和能力已有实机证据。整机及控制操作的验收范围分别列示。

The table summarizes existing hardware evidence and outstanding validation against repository baseline `acf136d`. The generated catalog above publishes capability-specific direct-read contracts: `adapter_only` identifies registered adapter code, with historical hardware coverage documented separately; `hardware_verified` identifies hardware evidence for the specified model, firmware and capability. Whole-model and control acceptance have separate scopes.

| Model / 机型 | Hardware evidence / 已有实机范围 | Remaining scope / 尚未完成 |
| --- | --- | --- |
| HPE DL325 Gen10 Plus | iLO 5 v2.96 sensor/power/MAC reads; BIOS/boot reads and temporary BMC-account CRUD are separately recorded. [Details](#hpe-dl325). | Single physical host; public inventory/GPU/netboot/media replay gaps remain. SOL and other controls are unverified. |
| HPE DL380 Gen11 | iLO 6 v1.80 reads; HTTP(S) media mount/eject and fan max/auto with restoration. [Details](#hpe-dl380). | Public inventory/GPU/netboot/pending-BIOS replay gaps; SOL, other controls and physical bulk are unverified. |
| Dell PowerEdge XE9780 | 1.30.60.52 / BIOS 1.9.16; 22 public read replays, ten direct-read contracts, IPMI SOL with host prompt and clean detach; nine-node fan/PSU reads. Recorded controls include BIOS base activation with OS NUMA confirmation, fan changes, PSU policy and HTTP media with cleanup. [Record](DELL-XE9780.md). | SSH host-console output, PXE port-2 failover, virtual AC cycle and other untested controls remain separate gaps. |
| SMC SYS-822GS-NBRT | 01.07.07.00; two separate observed-state snapshots; 348/364 identity and PSU reads, 256 complete fan reads and 92 NA/Absent cases. Separate [B200 opt activation evidence](hardware/smc/hgx/sys-822gs-nbrt/bios-profiles/README.md) records eight active targets and OS NUMA/GPU checks. [Read record](HARDWARE-VALIDATION.md). | Sixteen unidentified nodes and incomplete fan/bulk acceptance remain open. Current single-host read, staging, SOL and failed-media scope is in the [B200 model notes](hardware/smc/hgx/sys-822gs-nbrt/README.md). The two snapshots record observed power states; on/off control acceptance remains pending. |
| SMC SYS-822GS-NB3RT | 210 nodes; 01.07.04.00 (BIOS 1.5/2.0), 01.12.02.03 and 01.12.05.00 (BIOS 2.0). Four layouts each have 22 read replays and opt preview. [Record](HARDWARE-VALIDATION.md). | Fan/PSU faults and GPU null/503 responses remain; detailed inventory can exceed the default 60 s. Console with host output, writes and activation are not certified by this retest. |
| Aivres/KAYTUS KR9288-X3 | Raw model KR9288-X3-A0-F0-01; 56 nodes, 2.03.ee/ef, BIOS 04.00.07. Both layouts have 22 read replays, opt preview and MAC coverage. [Record](HARDWARE-VALIDATION.md). | OEM VMMService HTTP 500 persists on sampled nodes; readable standard slots may have unknown insertion. PSU faults, console and untested controls remain open. The former firmware/MAC archive gaps are closed. |
| SMC GB300 GB NVL | 70.02.02.01 compute direct reads, preserved rack role history and 2026-12-16 compute/media/GPU/BIOS supplements. Site pairing with N5500_LD and PF-1333-7RB/-9RB is recorded. [Record](HARDWARE-VALIDATION.md#smc-gb300-20261216). | Supplements cover the sampled resources and GPUs. Primary archive still has GPU/pending-BIOS/media replay gaps. The 16-shelf FRU sample and seven exception rechecks cover a subset of the 23 historical shelf failures; the remaining cases require individual follow-up. |
| Wistron GB300 Bianca PDB | 01.05.26.0305; 2026-12-14 bulk and 2026-12-16 rack reads, with SSD-absent evidence and versioned archive r2. [Record](HARDWARE-VALIDATION.md). | Dated records retain initial node/temperature failures and subsequent retry results. Explicit Redfish power needs the verified system selection. Console and untested controls remain unverified. |
| Lenovo GB300 HG635N_V2 | Prior compute, switch and shelf role validation is retained in the [fixed baseline](NVL-VALIDATED-BASELINE.json). | No new sample in this round; exact component associations and per-capability evidence remain to be recovered. Do not relabel historical hardware as untested. |
| NVIDIA N5500_LD | 88.0002.1961/1962; temperature and NVOS HSC evidence, Wistron rack checks and separate SMC field samples. [Record](NVL-VALIDATION.md). | BMC and NVOS evidence are distinct. HSC availability requires checks through the relevant BMC or NVOS interface; NVOS errors and counts apply to the recorded site. Routine NVSwitch fan commands are not offered. |
| Delta NVIDIA_PMC | Wistron-associated PMC 3.1.6; fan/PSU/temp/power/log/inventory evidence and rack checks. [Record](HARDWARE-VALIDATION.md). | Component identity is not a standalone system-vendor inventory value. Controls and other untested layouts remain unverified. |
| Lite-On PF-1333-7RB/-9RB | r1.3.9; fan/PSU/temp contracts, SMC site association, 16 selected FRU reads and normal/five-module/empty response samples. [Field sample](../tests/fixtures/smc_gb300_20261216/README.md). | Incomplete/empty responses and HTTP 401 are not full acceptance. Do not merge different shelf cases or generalize this site pairing. |
| Other registered models, including GB200 | Adapter registration and offline dispatch are listed by the CLI; historical exceptions remain scoped. | A code entry or GPU label alone is not model, firmware, control or physical-bulk validation. |

`offline_reads.gaps` 列出该份公开归档缺少回放覆盖的入口。判断设备支持情况和既有实测范围时，应同时查阅补充样本、控制记录及受限日志。写入、控制台和物理批量操作分别依据对应实机记录验收。

`offline_reads.gaps` lists entries missing replay coverage in that public archive. Assess device support and historical validation using supplementary samples, control records and restricted logs as applicable. Writes, console access and physical bulk operations each require their corresponding hardware acceptance records.

[Baseline](history/REFACTOR-BASELINE.md) · [Checklist](NEW-MODEL-CHECKLIST.md) · [Hardware](HARDWARE-VALIDATION.md) · [Dell](DELL-XE9780.md) · [NVL](NVL-VALIDATION.md)
