# Supermicro HGX B200 / SYS-822GS-NBRT

[中文](README.md) · [Index](../../../../README.md) · [Hardware record](../../../../HARDWARE-VALIDATION.en.md)

Single-host scope: BMC 01.07.07.00, BIOS 1.5. Full model acceptance remains incomplete.
Use `oem=smc platform=hgx gpu=b200 role=compute`. B300 evidence does not certify B200.

Verified reads cover five aggregate fan RPM channels, six physical PSUs, 44 temperatures,
inlet, 42 detailed hardware resources, eight GPUs, 15 MAC records (12 physical ports),
nine boot groups, eight PXE entries, active/pending BIOS, BMC information/time, FRU,
three distinct log services and tasks. Monitor uses three GETs including measured total
GPU watts (~1554 W); firmware show returns 81 lines with seven GETs.

Fan auto/max changed measured RPM and restored FullSpeed. `nodebios NODE --set QuietBoot=false` staged the first change. QuietBoot changed
true→false→true with all 862 active/pending attributes restored. `nodenetboot NODE prefer --slot 9 --port 2 --family ipv4` selected BF3 port 2,
then both complete boot arrays were restored using the production CLI. FixedBootOrder
group labels change with the preferred port: PATCHing old labels returned 400.
Replan against current labels when restoring. HTTP 202/ResetRequired is staging,
not proof of a successful PXE boot.

SOL returned the matching host login prompt. Ctrl-] detached with exit 0 and restored
the free payload bitmap. No login or serial service changes were made.

## Virtual media: earlier failure and recovery

The original text-only ISO failed with Connection Failure on both an ephemeral
port and HTTP 80. A configured URL did not establish retrieval; Inserted=false
did not establish cleared configuration. Keep the original read-only Image PATCH
and EjectMedia HTTP 404 evidence as historical results.

The 2026-12-18 recovery used the same HTTP ISO already configured in slots 1 and 2.
NAT-translated attempts arrived on management networking while replies used another
interface. A temporary HTTP reply policy enabled both mounts: Completed/100%,
Inserted=true and ConnectedVia=URI. EjectMedia then returned 200 for both slots.
All three final slots have Image=null, ImageName=null, Inserted=false/NotConnected.
Boot settings were unchanged; neither host nor BMC was restarted during recovery.
The temporary route and rule were removed. Original routing remains in place;
an administrator separately decides persistent network correction.

SAA 1.5.0 and recommended 1.5.0-p3 did not clear the residue; the operator's own
BMC reset also did not resolve it. Successful mount then eject worked on this
machine, but the internal firmware cause is not source-verified. Host optical
visibility remains unverified. No automatic clear or route modification was added.

[General procedure](../../../../VIRTUAL-MEDIA-NETWORK.en.md) ·
[Sanitized recovery](vm-evidence/recovery.json) ·
[Final-slot snapshot](vm-evidence/cleared-slots.redfish.json.gz) ·
[Checksums](vm-evidence/SHA256SUMS)

Media entries in the original 139-resource archive describe the earlier capture.
The separate four-resource snapshot records the final slots without implying
all resources were captured at the same time.

## Evidence and remaining scope

[Archive index](redfish-archives/MANIFEST.json): 139 successful resources, per-resource
timestamps, read dependencies, BIOS registry, firmware pages and media state.
This is a scoped capture, not a full-tree backup. Keep the historical absent-fan sample
and previous_capture provenance independently.

[OS supplement](os-evidence/inventory.json): VPD serial joins for eight CX7 adapters and
one BF3, complete PCI addresses, four permanent physical Ethernet MACs and eight GPU
power/limit readings. OS evidence is separate; normal BMC queries require no OS SSH.
Power readings were not synchronous and no workload acceptance was performed.

Host boot ID was unchanged. Power was queried as On; no shutdown, cycle, firmware write
or post-reboot BIOS/PXE activation occurred. Existing
[BIOS activation evidence](bios-profiles/README.md) retains its historical scope.
Earlier physical bulk failures were not closed by this single-host revalidation.
