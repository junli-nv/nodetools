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
| hgx | gigabyte | compute | unknown | * | - | adapter_only |  |
| hgx | hpe | compute | unknown | * | - | adapter_only |  |
| hgx | kaytus | compute | b300 | KR9288-X3-A0-F0-01 | 2.03.ee | hardware_verified | fan,inlet,macs,monitor,psu,temp |
| hgx | kaytus | compute | b300 | KR9288-X3-A0-F0-01 | 2.03.ef | hardware_verified | fan,inlet,macs,monitor,psu,temp |
| hgx | lenovo | compute | unknown | * | - | adapter_only |  |
| hgx | netweb | compute | unknown | * | - | adapter_only |  |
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

## HPE DL325 Gen10 Plus / iLO 5 v2.96

The independent adapter is `oem/vendors/hpe/generic/models.py`; samples are under
`docs/hardware/hpe/generic/proliant-dl325-gen10-plus/redfish-archives/`. See `inventory.example.ini`.
Put model strings containing spaces in group `:vars`, not inline host tokens.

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

本轮只做离线验收。下表列出历史实机证据和缺口。计算节点必须用 `nodeconsole` 看到主机输出并确认退出清理。未列出的控制、恢复和批量操作均不推定通过。
This review was offline. Historical evidence applies only to the listed operations. Compute nodes require host output and clean detach through `nodeconsole`. Unlisted controls, recovery and batch runs remain unverified.

| Model / 机型 | Replay variants / 回放用例 | CAP-CONSOLE | Historical evidence and gaps / 历史证据及缺口 |
|---|---:|---|---|
| HPE DL325 Gen10 Plus | 8 | Pending | BIOS, boot and virtual media status |
| HPE DL380 Gen11 | 10 | Pending | HTTP(S) mount/eject, cooling max/auto |
| Dell XE9780 | 10 | IPMI SOL passed | Temporary ttyS0 getty, login prompt, clean detach and release. SSH attach only. Fan/PSU on 9 nodes. PXE port 1 booted. Port 2 failover and power controls pending. |
| SMC SYS-822GS-NBRT | 2 separate on/off snapshots | Pending | 348/364 reachable, 348 PSU reads, 256 complete fan reads, 92 NA/Absent |
| SMC SYS-822GS-NB3RT | 10 | Pending | SSH SOL without host output. Missing archive 01.12.05.00 and MAC replay for 01.07.04.00 and 01.12.02.03 |
| KAYTUS KR9288-X3-A0-F0-01 | 5 | Pending | BMC prompt only. Missing archive 2.03.ee and MAC replay for 2.03.ef |
| SMC GB300 GB NVL | 6 | Pending | Component bindings need confirmation |
| Wistron GB300 Bianca PDB | 7 | Pending | Additional private event log evidence |
| Lenovo GB300 HG635N_V2 | No new sample | Pending | Historical role checks, component bindings need confirmation |
| GB200 | Dispatch only | Pending | No new live evidence |
| N5500_LD | 1 Redfish | N/A | Three separate NVOS records |
| Delta NVIDIA_PMC | 5 | N/A | Additional private event log evidence |
| LiteOn PF-1333-7RB / -9RB | 4 each | N/A | Component reads only |

[Baseline](REFACTOR-BASELINE.md) · [Checklist](NEW-MODEL-CHECKLIST.md) · [Hardware](HARDWARE-VALIDATION.md) · [Dell](DELL-XE9780.md) · [NVL](NVL-VALIDATION.md)
