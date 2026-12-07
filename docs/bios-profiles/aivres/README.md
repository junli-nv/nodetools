# Aivres/KAYTUS BIOS opt references and acceptance gaps

The target is one NUMA domain per CPU socket, CPU virtualization disabled.
Intel uses SNC disabled / VMX disabled. AMD uses NPS1 / SVM disabled with
L3 Cache as NUMA disabled. Never use NPS0 to merge sockets. Verify active
values and OS CPU/memory topology after a separately arranged reboot.

Profiles use CPU vendor and complete BIOS capabilities, without a model
whitelist. Every target needs an unambiguous writable enumeration in the
firmware AttributeRegistry. Missing metadata rejects preview and staging.
Follow advertised resource links; use the parent BIOS ETag, read every target
back, and never reboot automatically. Manual --set remains independent.

## Formal SPEC CPU references

CPU reference configurations can be found at https://www.spec.org/cpu/ .
Use actual Platform Notes from formal results, not generic flags descriptions.
CPU2017 is a historical suite retired in November 2026.

| Report | Reference hardware | Adopted / excluded |
| --- | --- | --- |
| [cpu2017-20250701-49042](https://www.spec.org/cpu2017/results/res2025q3/cpu2017-20250701-49042.html) | KAYTUS KR2280V3, Xeon 6761P, BIOS 02.03.01; one socket, 512 GB / 8 DIMMs | Candidate hardware-prefetch disable and virtualization disable. Reject SNC enable. Record EPB performance without changing power-control ownership. |
| [cpu2017-20251103-50265](https://www.spec.org/cpu2017/results/res2025q4/cpu2017-20251103-50265.html) | KAYTUS KR2280V3, Xeon 6787P, BIOS 03.07.03; two sockets, 1 TB / 16 DIMMs | Confirms virtualization disable; EPB reference does not authorize BIOS/OS ownership changes. |
| [cpu2017-20250701-49029](https://www.spec.org/cpu2017/results/res2025q3/cpu2017-20250701-49029.html) | KAYTUS KR2280V3, EPYC 9375F, BIOS 01.08.0; two sockets, 1536 GB / 24 DIMMs | Adopt SVM disable. Replace NPS4 with operator-required NPS1. Do not copy scrub, determinism, cTDP or package power settings. |

Boards are not separately identified in these reports. The Intel prefetch
candidate is a same-OEM Xeon 6 reference, not an exact KR9288/6767P match.
It needs application validation; it is not a GPU-workload recommendation.
Memory clocks, SMT and C-states are not changed.

AMD NPS1/L3-domain semantics additionally follow AMD document 58467, revision
2.3 (2026-09-24), sections 2.3 and 3.3:
https://docs.amd.com/v/u/en-US/58467_amd-epyc-9005-tg-bios-and-workload .
NPS1 is an explicit operator override of the SPEC submission's topology.

## Hardware coverage

The existing sanitized HGX B300 archive
`../../redfish-archives/hgx/b300/aivres-kaytus-hgx-b300-kr9288-x3-a0-f0-01-bmc-2.03.ef-20261128.redfish.json.gz`
covers KR9288-X3-A0-F0-01, BMC 2.03.ef, BIOS 04.00.07 and two Xeon 6767P CPUs.
It has nested BIOS attributes and an advertised Settings link, but no
AttributeRegistry. A live read-only HGX390 check on 2026-12-07 confirmed this
and no BIOS registry in Registries. Automatic opt is refused on that layout;
no substitute registry is invented. Existing --set remains available.

The archive replay verifies safe rejection, not successful opt acceptance.
Other fixtures use synthetic registries. Intel/AMD staging, activation, OS
topology and application performance remain unverified. AMD has no matching
real BIOS/registry sample in this change. No new certification is claimed.
