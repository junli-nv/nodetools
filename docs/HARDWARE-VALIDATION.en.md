# Historical hardware validation notes


## 验证记录导航 / Validation navigation

下列链接定位具体日期和范围；旧失败、当时无法访问的环境与后续重试分别保留。当前逐机型概览见[支持目录](SUPPORTED_PLATFORMS.md#refactor-acceptance)，不是所有机型都在最新代码上重新实测。

The links identify dated evidence, not universal current-code certification. Earlier failures and later retries remain separate; see the [model overview](SUPPORTED_PLATFORMS.md#refactor-acceptance).

| 范围 / Scope | 记录 / Evidence |
| --- | --- |
| HPE DL325 / DL380 | [DL325](SUPPORTED_PLATFORMS.md#hpe-dl325) · [DL380](SUPPORTED_PLATFORMS.md#hpe-dl380) |
| Dell XE9780 | [read/control boundaries](DELL-XE9780.md) |
| SMC / Aivres-KAYTUS HGX B300 | [2026-12-16](#hgx-b300-20261216): six firmware/BIOS layouts, representative reads and bulk sensor results |
| SMC GB300 and paired shelves/switch | [2026-12-16](#smc-gb300-20261216): scoped field checks and unresolved shelf exceptions |
| Wistron GB300 rack | [2026-12-16](#wistron-gb300-20261216): compute, NVSwitch and shelf CLI checks |
| Lenovo GB300 / original role checks | [preserved baseline](NVL-VALIDATION.md) |
| B200 / remaining model evidence | [per-model status](SUPPORTED_PLATFORMS.md#refactor-acceptance) and the dated records below |

[Documentation index](README.md) · [Current developer guide](DEVELOPMENT.en.md)

These dated records preserve the tested models, firmware, scope, results and remaining gaps. Each conclusion applies to the code revision and devices identified in its record. Request-count certification is tracked in certified-reads.json; source payloads and manifests are in hardware/MANIFEST.json. Product ownership is explained in [NVL validation history](NVL-VALIDATION.en.md).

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

Set platform=nvl gpu=gb300, oem=wistron and role=compute for the compute tray. The default host system is Systems/system. An explicit system_id takes precedence. MAC collection uses two GETs for seven IPv4 PXE entries and three BMC interfaces and falls back to the plain BootOptions collection on the same system if expansion is unavailable.

Verified normal request counts and rows are 1/16 for Wistron fans, 2/2 for HSC input power, 1/1 for inlet, and 4/4 for monitoring. The Delta 3.1.6 shelf uses 1/12 for fans and 13/6 for PSUs. NVIDIA N5500_LD 88.0002.1961 uses one NVOS query each for HSC power and temperature. Wistron nodepsu --details retains the extended HSC telemetry.

| Device | Additional direct read | GETs | Output |
| --- | --- | ---: | --- |
| Wistron GB300 | `nodetemp` | 14 / 16 | 57 rows, 4 or 6 confirmed absent SSD sensors |
| Wistron GB300 | `nodeinventory --details` | 45 | Two system and 43 chassis identities in 22.7 seconds |
| Wistron GB300 | `nodeeventlog bmc` | 1 | The BMC returned an empty event collection |
| Delta NVIDIA_PMC | `pstemp` / `pspower` / `pseventlog` / `psinventory` | 1 / 1 / 3 / 1 | 33 temperatures, one power state, five events and four firmware rows |

Hardware inventory reads the full chassis link list and fetches identities over four connections with a shared deadline. Paged chassis expansion omitted members on hardware. Layout selection uses platform, OEM, role and generation.

An exclusive Slurm allocation verified max and auto fan control on one idle tray. All 16 rotors reported OK. Ranges were 13,845–25,869 RPM initially, 28,912–33,897 RPM at max, and 13,845–23,976 RPM after restoring auto.

The single-rack audit covered 18 compute trays, eight shelves and nine NVSwitch trays. After retries, 846 of 1,008 Wistron trays passed both fan and HSC checks. The same 162 BMCs in racks n03–n10 and p08 timed out during connection.

The [GB300 NVL archive manifest](hardware/MANIFEST.json) records partial captures and targeted additions. Event contents stay in private acceptance records.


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


#### HGX direct-read coverage

The two verified B300 models were checked with automatic discovery and with
explicit inventory settings (`platform=hgx` and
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



<a id="smc-gb300-20261216"></a>

### 2026-12-16 SMC GB300 components and read-only checks

This cluster pairs SMC GB300 compute trays (GB NVL, 70.02.02.01) with NVIDIA
N5500_LD (88.0002.1962) and Lite-On PF-1333-7RB and PF-1333-9RB (r1.3.9).
The November archives and current samples establish this combination for this
cluster only. Keep hardware detection for other SMC deployments.

- Compute nodeinventory and nodemon succeeded. Replay supplements cover the HGX
  baseboard, four GPUs, three virtual media members and BIOS Settings. Writes remain untested.
- NVOS temperature reads succeeded. One switch BMC required a password change.
  Another reported 88.0002.1962.
- With an explicit chassis_id, nodefru reads the selected shelf chassis first.
  All 16 sampled shelves returned serial numbers, eight of each model. Separate
  checks of seven historical exceptions found five with six NA readings, one
  with one missing and five valid readings, and one HTTP 401. The remaining
  historical exceptions were outside this sample.

### 2026-11-28 SMC GB300 archive and bulk checkpoint

Four redacted master archives now cover SMC GB NVL 70.02.02.01,
Lite-On PF-1333-7RB and PF-1333-9RB r1.3.9, and NVIDIA N5500_LD 88.0002.1962.
See hardware/MANIFEST.json and SHA256SUMS.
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


### 2026-12-13: live retest of current SMC / Aivres-KAYTUS code

This was a read-only live retest of existing capabilities, reusing prior offline verification rather than starting fresh certification or a full Redfish archive. The starting revision was `59d8e7f`. Two observed defects were fixed: duplicate modern/legacy PSU aliases and incorrectly rejected empty event logs. No BMC configuration, log clearing, reset, firmware update or reboot was performed. Raw responses, device mappings and command records remain restricted.

Coverage: 266 HGX B300 systems identified from the devices: 210 Supermicro `SYS-822GS-NB3RT` and 56 KAYTUS `KR9288-X3-A0-F0-01`. SMC firmware/BIOS groups were 01.12.02.03/2.0 (88), 01.07.04.00/2.0 (114), 01.12.05.00/2.0 (2), and 01.07.04.00/1.5 (6). KAYTUS groups were 2.03.ef/04.00.07 (53) and 2.03.ee/04.00.07 (3). This adds no live B200, NVL or AMD acceptance.

Configured fan, PSU, temperature, inlet, monitor, MAC and firmware reads completed on all six representatives. Other core read commands and active/pending BIOS reads were exercised. Twelve inventory entries lacked OEM configuration; discovery overhead was recorded separately and temporary Host configuration was used for configured-route tests, leaving the original inventory unchanged.

Final paired batches used jobs=24, effective Redfish request timeout=30s and node budget=60s. Every selected node returned a result; transport closure was checked. Completeness below concerns numeric readings, not hardware health.

| Vendor / command | Complete nodes | Expected rows/node | GETs | Seconds |
| --- | ---: | ---: | ---: | ---: |
| KAYTUS fan | 56/56 | 40 | 106 | 4.809 |
| KAYTUS PSU | 55/56 | 8 | 106 | 12.418 |
| SMC fan | 209/210 | 6 | 220 | 2.840 |
| SMC PSU | 208/210 | 6 | 1683 | 7.710 |

Peak process RSS was 107176 KiB. Numeric gaps concern one KAYTUS PSU fault, one SMC system reporting all fans and PSUs Absent/NA, and another SMC system reporting five PSUs. Zero-speed fans and Critical/Warning PSUs remain device alarms. An Absent response does not establish physical absence or a powered-off system.

All 210 SMC systems had SNC and CPU virtualization disabled. Of these, 68 matched all eight active opt targets and 142 differed; no settings were changed. KAYTUS SNC was disabled, while two systems still had CPU virtualization enabled. Four SMC opt read-only previews succeeded; both KAYTUS firmware versions omitted BIOS AttributeRegistry and the preview correctly refused to bypass allowed-value validation. OS activation of one NUMA domain per socket was outside this BMC-only retest.

Retained limitations: SMC detailed inventory exceeded the default 60-second node budget on all four representatives; an initial KAYTUS inventory query timed out. Empty logs now require HTTP 200, empty Members and explicit zero count. Existing HMC log variants reuse the host log source and do not establish independent HMC coverage. Device controls, interactive features and performance were not tested.

Existing saved evidence was sufficient for the requested reads and BIOS review; unrelated collection was stopped. A sanitized two-response PSU regression fixture preserves the observed alias defect and is explicitly not a full device backup.

2026-12-13 follow-up: per-setting opt previews returned 0 on KAYTUS BMC 2.03.ef and 2.03.ee / BIOS 04.00.07, with 11 GETs each in 3.684/4.000s. Seven targets were planned; LLC Dead Line Alloc, Stale AtoS and unconfirmed EPB encoding were explicitly excluded. The earlier missing-description preview blocker is resolved. No live BIOS writes, reboot or performance testing occurred.


### 2026-12-14: SMC B300 / Aivres-KAYTUS nodemon gaps

Starting revision: 0ba1c8e. Six representatives used the existing site inventory
and one production nodemon sample. Coverage includes SMC 01.12.02.03/BIOS 2.0,
01.07.04.00/BIOS 2.0 and 1.5, 01.12.05.00/BIOS 2.0, and KAYTUS 2.03.ef/2.03.ee.
All six returned inlet, node watts, GPU watts and minimum/maximum RPM in 2.099s.
Configured SMC used 3 GETs, KAYTUS 1; an unconfigured SMC used 8 after identity
discovery, and its CSV was also verified. No BMC writes occurred.

Fixed hardcoded missing SMC B300 GPU power and standard chassis selections
falling back to legacy monitoring. Missing optional GPU watts now produce NA
without a sample error. Other required metrics remain independently checked;
zero RPM is preserved. Known-layout exports prioritize the missing dependency.

Updated normal machine Redfish archive versions, with immutable originals and
distinct original/supplemental times retained; no command-specific archive type.
The analogous SMC NVL archive gap was filled from existing matching-firmware
evidence without new NVL hardware access. This is representative read-only
coverage, not proof that every device is healthy or new whole-model acceptance.

## GB300 NVL read audit · 2026-12-14

Capture baseline 2c0cb81. Run python3 -m pytest -q tests/test_read_audit_replay.py from the repository root. The table shows the initial batch. All selected devices completed the query.

| Command | Passed / selected | Jobs | Readings per device | Requests | Seconds | P95 seconds | Max seconds | CPU seconds | Peak KiB |
|---|---|---|---|---|---|---|---|---|---|
| psfan | 376 / 376 | 48 | 12 | 1848 | 8.01 | 1.1252 | 1.1817 | 2.261 | 18432 |
| nvswpsu | 422 / 423 | 24 | 1 | 836 | 16.398 | 0.9648 | 3.0898 | 0.56 | 18432 |
| nodefan | 846 / 846 | 64 | 16 | 874 | 12.046 | 1.101 | 7.8406 | 1.933 | 18432 |
| pspsu | 376 / 376 | 48 | 6 | 6728 | 23.761 | 3.0911 | 3.1341 | 6.127 | 18432 |
| nodepsu | 846 / 846 | 64 | 2 | 1692 | 9.005 | 0.766 | 3.2421 | 2.129 | 36864 |

Of 1,960 devices, 1,645 reported identity and firmware. Nine racks with 315 devices did not respond. One representative per confirmed model and firmware ran the read suite. The 43 offline cases verify output counts for three representative devices. Five additional samples cover exceptions. The replay excludes event logs, task records, IPMI, UPHY and health commands. NVOS samples are separate. Each resource has its own capture time.

- Compute trays. All 846 returned fan and power readings. Monitoring returned all five metrics on 833 initially and 13 on retry. Temperature met the 57-field contract, including four nullable slots, on 833 initially, nine on retry and two on individual checks. Two remained incomplete due to extra absent SSD sensors or a missing aggregate response. Redfish power status needed system_id=system. IPMI was checked independently.
- Switch trays. NVOS HSC succeeded on 422 of 423. One denied access. A different tray returned two BMC temperatures and eight NVOS readings. The representative ran NVOS 25.02.4347 with 144/144 UPHY enabled. An empty BMC PSU collection does not rule out HSC telemetry.
- Power shelves. All 376 returned complete PSU, fan and temperature fields. Two slot 5 supplies reported Critical / Disabled at 0 W output. Generic firmware discovery received HTTP 400 from Systems. psinventory returned four components.

## Dell PowerEdge XE9780
2026-12-22 read-only check on one XE9780. One expanded NetworkAdapters GET discovers IB ports. Both Slot 1 Ethernet rows remained. Both Slot 6 BlueField-3 IB addresses matched AssociatedNetworkAddresses. Embedded IB was excluded. Other generations and mixed cards were tested offline only.

2026-12-22 read-only check on one XE9780. Both expanded and individual EthernetInterfaces lacked Slot 6 MACs. The NIC function returned 404. nodemacs recovered both addresses from the matching InfiniBand.Slot.6 NetworkPorts AssociatedNetworkAddresses. Port 2 matched BOOTIF. Both Slot 1 records retained their values, four rows total. Slot 6 UEFI paths and speeds remained null. Live protocol mode was not verified. Boot settings were untouched.

2026-12-15 · XE9780 · 9/9 · nodefan 180 RPM readings (3.699 s), nodepsu 108 PSU readings (3.901 s). CAP-CONSOLE IPMI SOL passed. Temporary serial-getty@ttyS0 produced the expected host login prompt. No login was attempted. Ctrl-] exited with code 0. SOL activation bitmap 0000 → 0100 → 0000 confirms release. Restored inactive/disabled and root:dialout 0660.

iDRAC 1.30.60.52, BIOS 1.9.16. The standard capture contains 251 resource records, including a collection of 127 host sensors. All 22 read replays matched live row counts, including 85 firmware entries. The sample has four Ethernet MACs and eight separate InfiniBand ports. HGX returned 24 readings across eight GPUs.

Ten-node nodemon fell from 15.43 s to 5.78–6.22 s with GPU power on nine nodes. BIOS reads with known identity took 1.74–1.92 s. Ten-node audits returned 200 fans in 4.69 s and 120 PSUs in 4.45 s.

On two systems all 20 fans reached 100% PWM after 21.8 and 66 s respectively. PWM dropped about 34 and 54.5 s after restoring Off. Both retained their thermal profiles without reboot. These observations are sample timings. See certified-reads.json for certification scope.

[PSU / BIOS / BlueField coverage](DELL-XE9780.md)

### XE9780 additional evidence, 2026-12-15

Configured InfoRunner hardware and replay matched for BIOS (2 GETs, 89 lines), BootOrder (2, 3), PXE listing (5, 2) and VirtualMedia status (2, 2). The single 251-resource baseline retains the original SNC and boot order. Its supplement adds visible BIOS metadata and port associations. Ten exact read contracts now cover this firmware.

Base staged SNC Disabled. A separate manual RACADM job completed after reboot, with NUMA domains changing from four to two. A later network boot used BF3 port 1, verified with BootCurrent and the kernel network path. The dual-port order was set through efibootmgr. A stale iDRAC Settings order persisted. SSH serial connected and detached. New job scheduling and deferred PXE writes have offline tests. Full model certification remains open.

On the reserved node, the new prefer command reconciled the stale Settings order to the active dual IPv4 order. Independent Redfish and OS checks confirmed port 1, port 2, Ubuntu. BootCurrent remained port 1. The opt, apply and jobs commands issued 7, 9 and 6 GETs respectively with no changes, no new job and no reboot. Job creation through the new CLI remains an offline result.

[Offline acceptance and live gaps](SUPPORTED_PLATFORMS.md#refactor-acceptance)

### XE9780 single-node read check · 2026-12-15 UTC

Commit `6ae38d5`, Dell HGX B300, Xeon 6767P, BIOS 1.9.16, iDRAC 1.30.60.52. No reboot or configuration change. All 28 built-in audit cases returned data. Another 15 status checks and previews ran. All 425 recorded Redfish GETs returned 200. IPMI independently reported On. The audit used 20 s/request and 90 s/node. Timings are single observations.

- 24 cases avoided generic discovery. Inventory/details (36.80 s), inventory/gpu (15.07 s), fru (0.93 s) and fw/show (10.58 s) used discovery and lack fixed-path acceptance here.
- 20 fans, 12 PSUs, 12 temperatures, 4 MACs and 8 GPUs. All eight cards reported GPU temperature, HBM temperature and power. Nodemon took 1.32 s and reported about 1466 W GPU power. PSU mode A/B Grid Redundant, health OK. System rollup OK.
- Both BF3 ports configured as NIC. Current and Settings agreed on IPv4 port 1, IPv4 port 2, Ubuntu. SNC and CPU virtualization disabled, PerfOptimized, no pending BIOS changes. Five BIOS jobs completed. Five unrelated SupportAssist collection jobs showed exceptions. Both media slots empty.
- The 251-resource standard sample passed checksum verification. All 22 public replay row counts matched. P2P bridge versions and previous firmware entries differed. Restricted offline replay matched all 28 request path/status multisets, row counts, sensor readings and audit states. SEL, task bodies and site identifiers remain private. See [Dell evidence](DELL-XE9780.md) for the projected job fields.
- No new acceptance of interactive console, AUX reseat, log clearing, BF3 switching, BIOS job creation, PXE port 2 failover or bulk controls. Earlier evidence retains its original scope.


<a id="hgx-b300-20261216"></a>

### 2026-12-16: post-refactor SMC / Aivres-KAYTUS read-only retest

Baseline 448e533 plus the delivered media-status and snapshot-path fixes.
The site inventory was migrated to gpu, bmc_username and separate IPMI credentials;
266 addresses and credentials were preserved, 12 missing labels were verified
against BMC identity and completed, and mode 0600 retained. No retired field or
compatibility alias was restored. Inventory, raw responses, full logs and source
mapping remain private.

Identity reads covered 210 SYS-822GS-NB3RT and 56 KR9288-X3-A0-F0-01 nodes:
SMC 01.12.02.03/BIOS 2.0 (88), 01.07.04.00/2.0 (114),
01.12.05.00/2.0 (2), 01.07.04.00/1.5 (6), and KAYTUS
2.03.ef/04.00.07 (53), 2.03.ee/04.00.07 (3).
Seven representatives cover all six combinations and both aivres/kaytus labels.
Each ran 28 read-audit cases covering sensors, monitor, power status, event
sources, firmware/hardware/GPU inventory, MACs, active/pending BIOS, boot order,
PXE, media, BMC information/time, FRU and tasks. Actual CLI checks also exercised
opt dry-run, two monitor samples, default and explicit IPMI/Redfish power status,
and BMC IPMI state. IPMI power status and sol info returned on all seven;
SOL configuration reads are not interactive-console acceptance.

| Paired bulk check | Complete / selected | Expected rows/node | GET | Seconds |
| --- | ---: | ---: | ---: | ---: |
| KAYTUS fan | 56/56 | 40 | 56 | 3.388 |
| KAYTUS PSU | 55/56 | 8 | 56 | 11.303 |
| SMC fan | 209/210 | 6 | 210 | 4.014 |
| SMC PSU | 208/210 | 6 | 1673 | 15.257 |

Site concurrency 24 was retained. All 532 node/capability results were persisted
incrementally and all transports closed; peak RSS was 35892 KiB. Complete reads
do not imply healthy hardware. HGX436 PSU5 lacks a valid reading, HGX504 reports
six unavailable fan/PSU groups, and HGX613 reports only five PSUs. No inference
of physical absence or host power state was made. Monitor returned 266 rows in
14.430 seconds without separate missing-value messages. GPU_W was NA on eight:
a scoped recheck returned HTTP 503 for HGX504/HGX663, and HTTP 200 with null
Reading for HGX538/HGX554/HGX586/HGX167/HGX169/HGX661.

**The SMC detailed-inventory default-budget limitation remains.** HGX478,
HGX582 and HGX061 exceeded the site 60-second budget. Separate, explicit
Retries with `--node-timeout 120` returned all 81 rows / 84 GET in 61.038, 54.375 and
77.104 seconds; HGX462 completed within the default budget. Defaults were not
changed or retries counted as default success. An attempted parallel-read
change did not resolve every timeout and was withdrawn. Both currently tested
01.07.04.00 BIOS layouts expose 36 Thermal rows, adding MemberId=35 relative
to the older 35-row sample. The fixture/contract follows these observed layouts;
historical evidence remains in Git.

**Media fix and limitation.** VMMService consistently returned HTTP 500 on
HGX260/HGX346. Standard VirtualMedia exists without a Manager link, reports
/VirtualMediaCD for /VirtualMedia/CD, and has null Inserted. The adapter now reads
the verified fixed collection, validates completeness and matching slot Id,
accepts only that missing-slash alias, and displays unknown insertion as NA
with an explicit OEM-service-unavailable notice. Both machines returned their
two slots; this does not certify service recovery or mounting. Mount preparation
still fails before any write when the OEM service is unavailable. The normal
representative's status remains working.

Six snapshots now replay 22 applicable read cases and BIOS opt preview each,
closing the old MAC, boot, detailed/GPU inventory and SMC BIOS-option-description
gaps, plus the missing 2.03.ee, 01.12.05.00 and separate BIOS 2.0 layout.
Only resources already read for these capabilities were added; no full-tree
recrawl. Explicit local registry paths and Location.Uri are supported without
adding default root probes. previous_capture retains the prior file, Git revision
and SHA256; unrelated prior responses remain, and mixed-time supplements are
not presented as atomic full backups. Event/task bodies remain private.

No B200, NVL or AMD hardware was available. Power controls, fan changes,
BIOS writes/activation, log clearing, media mounting, BMC resets, firmware
updates, OS NUMA/virtualization and performance were not tested. Prior evidence
retains its original scope.

<a id="wistron-gb300-20261216"></a>

### Wistron GB300 NVL · 2026-12-16 · d9b8b11

One rack, read-only CLI. Each role used its full range and one worker per host. Compute 01–18, NVSwitch 01–09, Power Shelf 01–08. Reference compute BMC 01.05.26.0305, NVOS 25.02.4347, shelf PMC 3.1.6. Counts are HTTP GET sends or local SSH launches. Rows exclude headers and errors. CLI CPU includes user and system time. Peak CLI RSS was 18 MiB per run, excluding child processes.

| Command | Hosts OK | Rows | Requests | Wall s | CPU s |
|---|---:|---:|---:|---:|---:|
| `nodefan check` | 18/18 | 288 | 18 | 1.28 | 0.20 |
| `nodepsu check` | 18/18 | 36 | 36 | 1.02 | 0.21 |
| `nodefru` | 18/18 | 36 | 54 | 4.65 | 0.21 |
| `nodemon --count 1` | 18/18 | 18 | 72 | 9.37 | 0.24 |
| `nodetemp` | 17/18 | 969 | 251 | 18.65 | 0.42 |
| `nodetemp` | 18/18 | 1026 | 254 | 15.36 | 0.44 |
| `nodetemp --no-cache` | 18/18 | 1026 | 344 | 12.91 | 0.49 |
| `nodetemp --no-cache` | 17/18 | 969 | 344 | 14.20 | 0.46 |
| `nodetemp --no-cache` | 18/18 | 1026 | 344 | 20.88 | 0.59 |
| `nvswhc --check version,health --details` | 9/9 | 9 | 9 SSH | 4.79 | 0.16 |
| `nvswpsu --details` | 9/9 | 9 | 9 SSH | 0.40 | 0.16 |
| `nvswtemp` | 9/9 | 72 | 9 SSH | 0.56 | 0.16 |
| `nvswuphy status` | 9/9 | 9 | 9 SSH | 42.51 | 0.16 |
| `psfan check` | 8/8 | 96 | 8 | 0.29 | 0.18 |
| `pspsu check` | 8/8 | 48 | 104 | 2.21 | 0.25 |
| `pstemp` | 8/8 | 264 | 8 | 0.48 | 0.18 |

Repeated commands appear in run order with unchanged concurrency and node deadlines. One host returned incomplete ThermalMetrics on the first default run. One host failed on the second uncached run, for which only an error marker was retained. Both batches preserved the other 17 hosts. Identical retries succeeded. Transport timeouts were not counted separately.

The successful default run used 180 ThermalMetrics and 74 SSD state requests. Each tray needed ten summary GETs plus four or six checks for null readings. Uncached runs added 90 identity requests. The default UPHY deadline covered all 1,296 ports. A prior explicit 22-second limit left unknowns on every switch. A 52-second retry read all ports.

Archive r2 retains the December 14 capture date and adds four SSD responses with timestamps from the existing individual sensor sample. Each previous_capture links to the preceding file, commit and SHA256.


### nodemacs default-output correction (2026-12-16)

Reviewed the ten legacy HGX vendor directories: Aivres, AMI, BYD, Compal, Dell, DGX, Gigabyte, Lenovo, Netweb and SMC. SMC restores ID, name, description, MAC, link and speed. Aivres/KAYTUS restores every port, original fields and address format, and management interfaces. AMI, BYD, Compal, DGX, Gigabyte and Netweb restore management interfaces in the default invocation; Dell restores link and speed. Each OEM owns paths, fields and formatting, retaining device-returned order.

Read-only comparison covered seven existing representative nodes: SMC SYS-822GS-NB3RT with three BMC versions and two BIOS layouts, and KAYTUS KR9288-X3 with two BMC versions. SMC returned 9 rows per node; Aivres/KAYTUS returned 18. Raw responses were compared item by item using the legacy field expressions. Six matching machine snapshots received scoped MAC-response supplements, retaining resource times and prior revision/checksum references. Offline CLI regressions verify complete output and exact requests: 11 GETs for SMC and 31 for Aivres/KAYTUS. No device writes were performed. Other HGX vendors were checked against legacy source and offline regressions, without new hardware acceptance.

The two saved SMC SYS-822GS-NBRT B200 snapshots contain sensor evidence without NIC resources; MAC replay remains an evidence gap. Two Wistron temperature-only exception snapshots also lack MAC scope; use their full machine snapshot. Snapshot replay and new-model acceptance remain separate. This review does not broaden live inspection.

2026-12-17 · Wistron GB300 nodemacs reads Redfish BootOptions and Manager EthernetInterfaces in device order. It reports NA for an unreported MAC and never queries the host OS. Two trays matched all 20 CLI lines. BMC_0 returned eth0, eth1 and hostusb0. Redfish Boot000C has only the Intel I210-T1 name. Host UEFI and ethtool independently agreed on the permanent address of enP5p9s0 at 0005:09:00.0. The manifest stores masked host evidence separately.


SMC GB300 locating-field review: the saved snapshot already contains seven network boot entries with MAC, location label, name and full PCI/UEFI path. The previous default output retained only boot ID and MAC, a code-level field loss. The SMC OEM now preserves those fields; nodebootorder also displays active order, names and paths. 2026-12-16 follow-up on two trays verified seven OS and four BMC rows (eth0, eth1, hmcusb0, hostusb0) and active boot order field by field. The 70.02.02.01 / BIOS 2.4b sample includes all eleven requested URIs. On one tray, VPD serials and permanent MACs matched BF3 p0/p1 to 0016:01:00.0/.1. CX8 VPD identifies each board but cannot distinguish the two controllers on it. No runtime card labels are inferred. Dell XE9780 now uses five comma-separated fields with CSV quoting for commas inside UEFI paths.


### 2026-12-17 SMC GB300 CX8

On one tray all four PCI VPD V3 values matched distinct IRoT UUIDs. Pair each IRoT with the same-numbered CX8 firmware entry and check RelatedItem, ContainedBy and boot PCI labels. Two more BMCs showed consistent MAC offsets. One lacked IRoT. Sample only, no runtime inference.

| PCI BDF | Boot | NetworkAdapter |
|---|---|---|
| 0000:03:00.0 | Boot0002 | IO_Board_0_CX8_0 |
| 0002:03:00.0 | Boot0003 | IO_Board_0_CX8_1 |
| 0010:03:00.0 | Boot0005 | IO_Board_1_CX8_0 |
| 0012:03:00.0 | Boot0006 | IO_Board_1_CX8_1 |

### 2026-12-18 SMC HGX B200 read fixes

One SYS-822GS-NBRT, BMC 01.07.07.00, BIOS 1.5; baseline 1e66a91 plus this
working-tree change. The existing site inventory and 10-second request /
30-second node defaults were retained. Neither host nor BMC was restarted.
Four dynamic inventory workers read all 42 hardware resources in 18.145 seconds,
with 42 HTTP 200 responses. Listing Chassis determines actual membership;
no component range was removed or capped.

| Read | GETs | Rows |
| --- | --- | --- |
| Temperature / inlet / fan / PSU / monitor | 1 / 1 / 1 / 8 / 3 | 44 / 1 / 5 / 6 / 5 |
| GPU / BMC information / BMC time / FRU | 2 / 1 / 1 / 1 | 8 / 4 / 1 / 1 |
| Host / BMC / HGX logs | 1 / 1 / 1 | 67 / 32 / 0 (valid empty collection) |
| MAC / PXE | 52 / 36 | 15 / 8 |

All twelve physical ports retain model, slot and port associations. The BF3 pair
belongs to slot 9 and the onboard pair to slot 0; explicit boot B/D/F labels are
preserved. Down, zero-address and virtual records remain in device order.
These interfaces did not expose PCI addresses for the eight CX7 ports or PCI
domains; none were inferred. NVMe_SSDB remains Absent/NA and the independently observed HMC GPU total is now about 1554 W.

Earlier auto/max fan controls on this host changed actual RPM and restored the
original FullSpeed mode, with healthy temperature/fan readback. The expanded
active sample preserves prior evidence through previous_capture; the historical
absent-fan sample remains independent. Event/task bodies remain restricted.
Firmware writes, reboot-dependent activation, power control and closure of physical bulk gaps remain unverified. Model certification remains incomplete.

Additional checks: firmware show 81 lines/seven GETs; both task entries two lines/three GETs. Scoped active archive: 139 successful resources, 22 read replays without dependency gaps. Separate OS VPD evidence joins eight CX7 and one BF3 to full PCI addresses; four physical Ethernet ports have permanent MACs.

QuietBoot and PXE staging/restoration passed. All 862 active/pending BIOS attributes and both boot arrays match baseline; PXE rollback required replanning dynamic group labels after old-label PATCH returned 400. SOL verified the host login prompt, exit 0 and released occupancy. Host boot ID was unchanged; original FullSpeed restored. Both media tasks ended in Connection Failure. All slots are not inserted; temporary HTTP files removed. Slot 1 retains the test URL: Image is read-only and EjectMedia returns 404; exact restoration is incomplete. See [model notes](hardware/smc/hgx/sys-822gs-nbrt/README.en.md).

### 2026-12-18 nodevm reply-path diagnosis and SMC B200 cleanup

Direct Redfish recovery on base 46d73d7 completed mounts/ejects in two slots after temporary HTTP reply routing; all three slots ended empty, boot settings unchanged and temporary policy removed. No host/BMC restart; host optical visibility unverified. The new diagnose CLI was then checked read-only on hardware: default probe, observed source/interface suggestions and empty capture window, 15 GETs, no device writes and unchanged routing rules. New-CLI capture combined with a BMC mount was not repeated; existing sanitized packet headers have offline replay. IPv6, HTTPS and other OEM network diagnosis have automated-only or pending hardware scope. See the [model evidence](hardware/smc/hgx/sys-822gs-nbrt/README.en.md) and [procedure](VIRTUAL-MEDIA-NETWORK.en.md).

## Dell XE9780 · IPv4 PXE / HTTP · BIOS 1.10.5 · iDRAC 1.30.65.51

Operator-provided pre- and post-reboot output on one XE9780 showed one embedded InfiniBand PXE entry replaced by four PXE and four HTTP IPv4 entries. Boot0002 now selects PXE on Slot 6 port 1 first. Port 2 PXE is sixth (Boot0005). This verifies enumeration and order only. Image loading and creation of a new job were not verified. [Dell XE9780](DELL-XE9780.md)

## NVIDIA DGX B300 · 2026-12-23

DGX B300 `base --dry-run` targets PCT off, VMX off, NUMA on and virtual NUMA off. `opt --dry-run` targets PCT on. Both compare Redfish values. Verify conflicting readings in Linux before retrying.

On 2026-12-23, all 40 DGX B300 nodes staged `PctEnable=Disable` and `ProcessorVmxEnable=Disable` via `--set`. All boot IDs changed. Across 160 CPU-bearing power domains, `intel-speed-select perf-profile info` showed SST-TF and SST-CP disabled and `core-power info` showed CLOS disabled. No OS reported the `vmx` flag. Redfish active and pending both showed Disable on 21 nodes and Enable on 19. Persistence across another boot was not tested.

One node passed SOL attach/detach and power status checks with 12 PSU readings and 64 nonzero fan readings. All 40 hosts enumerated eight GPUs each with Fabric Manager active.

## NVIDIA DGX B300 · DGXB300 · BMC 01.01.44 · 2026-12-21

Ambient temperature. nodeinlet selects the single valid TEMP_AMBIENT ReadingCelsius from DGX Thermal by name. Member IDs can change. Missing, duplicate or invalid readings never select motherboard or GPU board inlets. Text and JSON were checked on one host. The nvidia_dgx example specifies gpu=b300 for one Thermal GET. With no model in the field inventory, Systems/DGX is read first for two GETs total.

BIOS 01.00.08, Xeon 6776P. Use `nodebios NODE base --dry-run` or `nodebios NODE opt --dry-run`. Each preview uses four GETs after adapter selection (Systems/DGX, Bios, Bios/SD and English registry). BASE disables VMX and virtual NUMA and enables NUMA as targets. OPT includes BASE and checks the observed turbo, logical processor, HWP, EPB, latency, C-state, PCT, I/O, uncore and prefetch settings. Targets follow fleet values and the [CPU guide](CPU-OPTIMIZATION.en.md). No SPEC settings were imported from other models. PCT performance remains untested.

DGX B300 BIOS 01.00.08 has no configurable Redfish SNC option. SNC is not applicable. The OS on one host showed two sockets and two NUMA domains, one per socket, meeting the topology target. Only VMX differed. Both presets support preview only. Offline comparison used 40 active configurations with one identity and registry. Fleet staging, reboot and activation remain unverified. The [sanitized fixture](hardware/nvidia/hgx/dgx-b300/bios-preview.json) contains identity, settings link, selected values and registry entries. Tests simulate pending data.

One compute node, BIOS 01.00.08, dual Xeon 6776P, 2048 GiB, eight B300 SXM6 AC GPUs. With oem=nvidia platform=hgx gpu=b300, Thermal provides 64 RPM readings (40 chassis, 24 PSU) in one GET. The expanded PSU collection and 12 Metrics GETs provide output watts only. Input and native module health are unknown. Without gpu, five identity GETs precede each read. Thermal includes 121 readings and one absent TEMP_MB_1G_LAN. Monitor uses average chassis watts. GPU power is unavailable. Six host interfaces including one virtual and two manager interfaces match CLI output. Twelve network functions lack MACs. BF3 mapping remains open. Virtual media disabled, zero slots. No control, console or physical batch verification. See manifest for replay gaps.

[DGX B300](hardware/nvidia/hgx/dgx-b300/redfish-archives/manifests/compute/dgx-b300.json)

Default inventory reads succeeded for BMC info and time, FRU, GPU, current and pending BIOS and network boot listing. nodeinventory returned 70 lines once and timed out on retest. nodefw show timed out. Full firmware inventory remains unverified. Offline firmware results cover only captured BIOS and manager versions.

DGXB300 powered-off retest passed. Accept 40 absent chassis rotors without readings only with 24 PSU RPM readings and Off confirmed by Systems/DGX. Default output retains 40 NA values and 24 speeds. The check view shows Absent. Normal powered-on reads require no additional requests. [Off sample](hardware/nvidia/hgx/dgx-b300/read-exceptions/fan-off.json.gz)

DGXB300 PSU health follow-up on BMC 01.01.44. The original 13 GETs plus 24 slot sensor GETs returned 12 OK rows in 6.335 s with five additional identity GETs on the site configuration. IPMI reported presence for all 12 and the redundancy group reported OK. Native PSU health and physical fault behavior remain unverified.

DGXB300 optimized PSU read on 01.01.44. Depth-two expansion includes all 12 Metrics. With 24 sensor GETs and 5 site discovery GETs the total fell from 42 to 30. Paired CLI timings were 4.89/5.73 s before and 4.55/5.03 s after. A separate optimized read took 8.25 s.

### 2026-12-22 DGX B300 read-only retest

BMC 01.01.44 and BIOS 01.00.08. With default options on a powered-on host, nodeinventory returned 70 components in 9.52 seconds. nodefw show returned 73 lines in 7.17 seconds including host BIOS, BMC and HGX manager. The powered-off host also returned 73 lines using the inventory entry HGX_FW_BMC_0 for the unavailable HGX manager. Only this model's firmware collection uses a 20-second default read budget within the node deadline. The reader checks DataSourceUri against members and rejects missing or duplicate entries and unfinished pages.

nodemon reads HGX_Chassis_0_TotalGPU_Power_0 only when the host is on. Concurrent readings were 1850 W on the running host and NA on the powered-off host. The additional firmware and GPU readings came from a second powered-on host of the same model. The archived chassis and GPU readings are not simultaneous.

The running host exposed 18 network functions on 13 adapters. Six MACs matched the host interfaces including the virtual interface. Twelve functions exposed neither current nor permanent MACs. Two manager interfaces were separate. EthernetInterfaces → NetworkDeviceFunction → PCIeFunction identified 15b3:a2dc (BlueField-3 in local pci.ids). EthernetInterface1/2 mapped to NIC4, 00_53_00 functions 0/1. EthernetInterface3/4 mapped to NIC9, 00_CC_00 functions 0/1. These mappings apply only to this host.

Both base and opt previews showed VMX enabled. SNC is not applicable and does not count as configuration drift. No writes, reboots or performance tests were performed.

2026-12-22 DGX B300 (01.01.44) network retest. Default nodemacs returned 20 rows on a running node. Six host interfaces including one virtual interface and two manager interfaces retained their original fields. All 12 remaining functions were InfiniBand, four ConnectX-7 and eight ConnectX-8. Physical port and PCIe links located all 18 functions including four ports on two BF3 cards. Boot order 0007, 0006, 0004, 0009, 000A, 000B mapped to interfaces 3, 1, 0, 2, 4 and virtual 5. Network function responses supplied no IB GUIDs. OS, other firmware and fleet coverage were not verified.

Per-port comparison of the default CLI with the same Redfish responses passed on a running host (10.87 seconds) and a powered-off host (8.44 seconds), with 20 rows each. Legacy interface layouts lacking function links keep their original output.

The default DGX B300 Ethernet query supersedes the 20-row version above. Both hosts returned six host interfaces including one virtual interface and two manager interfaces. Fields and order matched the raw responses. The powered-off host took 1.06 seconds and the running host took 1.70 seconds. The site inventory required five identity requests and two EthernetInterfaces requests, with no IB or PCIe queries.

### DGX B300 virtual media · 2026-12-22

One running host, BMC 01.01.44. Initially disabled with zero slots. Enabling exposed four empty slots CD1 through CD4. Task 6 failed with InsertMediaError 408, root cause unresolved. Task 7 succeeded but the //host:0/path representation failed the original URL comparison. Task 8 completed when the shared polling budget ran out, causing a false failure. Both images were ejected by test URL and the service was disabled again.

With the fixes and default timeouts, mount enabled the service and attached a nonbootable ISO via NFS Stream in 23.75 seconds. Task 9 reached Completed on poll ten. CD1 reported Inserted and WriteProtected true, ConnectedVia URI and the expected full URL. CD2 through CD4 stayed empty. After eject all four reported inserted=False with no image. Stop restored Disabled and zero slots. The temporary export was removed. The host remained on and boot order was unchanged. Guest OS media detection, ISO boot, HTTPS, CIFS, other firmware and fleet operation were not tested.

## Supermicro SYS-822GS-NB3RT BIOS Setup (2026-12-29)

BIOS 2.0, BMC 01.07.04.00. Redfish `Once/BiosSetup/UEFI` read back as IPMI `a0 18` and opened the built-in EFI Shell (BootCurrent 0001). IPMI `chassis bootdev bios` read back as `80 18` and Redfish `Legacy`. After a power cycle, SOL displayed the Aptio Setup main menu at 274 seconds. The Redfish Legacy write path was tested offline.
