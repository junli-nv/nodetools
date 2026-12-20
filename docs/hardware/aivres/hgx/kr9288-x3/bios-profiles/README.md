# Aivres/KAYTUS BIOS opt: per-setting references and support

The operator requires one NUMA domain per CPU socket and disabled CPU
virtualization. SPEC settings are evaluated individually, against the
[GPU server baseline](../../../../../CPU-OPTIMIZATION.en.md#bios). CPU benchmark settings provide reference
candidates; GPU performance requires separate workload measurements.

## Intel GPU baseline

On KR9288-X3-A0-F0-01 BIOS 04.00.07 the current profile targets Hardware Prefetcher Enabled and KTI Prefetch Auto. These values match the captured active configuration. All other layouts retain both settings. The five remaining targets in the table are unchanged. Offline tests cover preview and simulated staging. Live writes, activation and performance remain unverified.

## Historical Intel preview

Saved evidence identifies KAYTUS KR9288-X3-A0-F0-01, two Xeon 6767P CPUs,
BIOS 04.00.07. Live read-only opt previews passed on BMC 2.03.ef and
2.03.ee on 2026-12-13: seven planned settings, 11 GETs per representative,
3.684 and 4.000 seconds. No BIOS settings were written.

| Native BIOS field | Target | Role / basis |
| --- | --- | --- |
| SocketMpLinkConfig.SNC | Disabled | Required operator topology |
| SocketProcessorCoreConfig.VMX | Disabled | Required virtualization policy; KAYTUS SPEC reference |
| SocketCommonRcConfig.Numa | Enabled | Required: retain NUMA across sockets |
| SocketCommonRcConfig.Virtual Numa | Disabled | Required when exposed: prevent extra splitting |
| SocketProcessorCoreConfig.Hardware Prefetcher | Disabled | Optional same-OEM Xeon 6 SPEC candidate |
| SocketPowerManagementConfig.Latency Optimized Mode | Enabled | Optional same-CPU SPEC candidate |
| SocketMpLinkConfig.KTI Prefetch | Enabled | Optional same-CPU SPEC candidate |

The historical previews proposed changing Hardware Prefetcher from Enabled to
Disabled and KTI Prefetch from Auto to Enabled; the other five values already
match on the two representatives. Other machines may have different active
values, including virtualization enabled; every invocation reads its own values.

| Candidate not adopted on this layout | Reason |
| --- | --- |
| LLC Dead Line Alloc = Disabled | Field is not exposed |
| Stale AtoS = Disabled | Field is not exposed |
| ENERGY_PERF_BIAS_CFG = Performance | Firmware exposes ENERGY_PERF_MODE_1, but its encoding is not established; leave unchanged |
| SNC = Enabled in SPEC | Conflicts with required one-domain-per-socket policy |
| Other-OEM prefetch, C-state, power-limit, memory or SMT settings | No justified mapping/adoption for this profile; preserve current values |

## Formal references and differences

CPU references come from actual Platform Notes in formal SPEC CPU results.

| Report | Reference hardware | Use |
| --- | --- | --- |
| [cpu2017-20250701-49042](https://www.spec.org/cpu2017/results/res2025q3/cpu2017-20250701-49042.html) | KAYTUS KR2280V3, Xeon 6761P, BIOS 02.03.01; one socket, 512 GB | Hardware-prefetch and virtualization disable candidates. Reject SNC enable; EPB encoding remains unresolved on KR9288. |
| [cpu2017-20251103-50265](https://www.spec.org/cpu2017/results/res2025q4/cpu2017-20251103-50265.html) | KAYTUS KR2280V3, Xeon 6787P, BIOS 03.07.03; two sockets, 1 TB | Further virtualization-disable and performance-bias reference. Does not establish KR9288 EPB IDs. |
| [cpu2017-20250407-47458](https://www.spec.org/cpu2017/results/res2025q2/cpu2017-20250407-47458.html) | Supermicro SYS-512B-WR / X14SBW-F, Xeon 6767P, BIOS 1.2; one socket, 512 GB | Same CPU: KTI prefetch enable; LLC Dead Line Alloc and Stale AtoS disable are unavailable on the target BIOS. Do not copy HPC/SNC enable. |
| [cpu2017-20250310-46876](https://www.spec.org/cpu2017/results/res2025q1/cpu2017-20250310-46876.html) | Dell R770, two Xeon 6767P, BIOS 1.2.6, 512 GB | Same CPU: latency-optimized mode enabled. Other cache/power settings are not imported. |
| [cpu2017-20250701-49029](https://www.spec.org/cpu2017/results/res2025q3/cpu2017-20250701-49029.html) | KAYTUS KR2280V3, EPYC 9375F, BIOS 01.08.0; two sockets, 1536 GB | Existing AMD reference: disable SVM; replace NPS4 with operator-required NPS1. No AMD live acceptance added. |

The cited reports cover KR2280 systems or the same CPU in other products.
Their applicability to KR9288/6767P depends on OEM, board, socket count,
memory population and BIOS version. Each adopted performance setting
requires application-level validation on the target system.

## Missing firmware BIOS option descriptions

The saved archive
`../redfish-archives/aivres-kaytus-hgx-b300-kr9288-x3-a0-f0-01-bmc-2.03.ef-20261128.redfish.json.gz`
already contains the required active/pending values and CPU identity.
No new full export is needed.

Prefer firmware-supplied option descriptions. For the known Intel KR9288 /
BIOS 04.00.07 layout only, the adapter contains explicitly scoped native string
mappings for the seven fields above. It checks identity, actual attribute
paths, types and recognized current/target values; it does not create a fake
firmware description or guess numeric IDs. A changed BIOS/model with no
established mapping fails required-policy validation before any write.
An exposed firmware description is validated rather than silently bypassed.

Required controls must be valid before staging. Optional missing, read-only,
ambiguous or unconfirmed values are listed as skipped; other supported settings
continue. Preview shows active, pending and target values plus exclusions.
Staging uses the advertised Settings link and parent BIOS ETag, preserves
unrelated settings, reads all adopted targets back, and never reboots.
Manual --set and base remain independent.

AMD keeps NPS1, SVM disabled and L3 Cache as NUMA disabled, with exposed topology
overrides checked. AMD requires its own firmware descriptions; the Intel native
mapping is never used for AMD.

## Validation boundary

Automated tests cover the saved layout through the full CLI, subset selection,
required-policy failures, numeric metadata handling, mapping boundaries,
staging/readback/idempotence and preservation of unrelated settings.
The old safe-rejection test is replaced by a successful saved-layout preview
with explicit exclusions. Live previews succeeded for both observed Intel
firmware revisions. Live staging, activation, OS NUMA topology and application
performance remain untested under the operator's read-only authorization.

Existing AMD semantics reference, retained without new AMD hardware validation:
[AMD EPYC 9005 BIOS and Workload Tuning Guide, 58467](https://docs.amd.com/v/u/en-US/58467_amd-epyc-9005-tg-bios-and-workload).
The operator-required NPS1 policy overrides the SPEC result's NPS4.
