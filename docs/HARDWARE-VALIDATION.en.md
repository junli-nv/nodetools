# Historical hardware validation notes

[Documentation index](README.md) · [Current developer guide](DEVELOPMENT.en.md)

These are preserved observations with their original firmware, coverage, failures and gaps. They are not a claim that current code was retested on all hardware. Request-count certification is tracked in certified-reads.json; source payloads and manifests are in hardware/MANIFEST.json. Product ownership is explained in [NVL validation history](NVL-VALIDATION.en.md).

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
