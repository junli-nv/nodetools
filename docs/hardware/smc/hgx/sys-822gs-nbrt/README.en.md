# Supermicro HGX B200 / SYS-822GS-NBRT

[中文](README.md) · [Index](../../../../README.md) · [Hardware record](../../../../HARDWARE-VALIDATION.en.md)

Single-host scope: BMC 01.07.07.00, BIOS 1.5. Full model acceptance remains incomplete.
Use `oem=smc platform=hgx gpu=b200 role=compute`. B300 evidence does not certify B200.

Verified reads cover five aggregate fan RPM channels, six physical PSUs, 44 temperatures,
inlet, 42 detailed hardware resources, eight GPUs, 15 MAC records (12 physical ports),
nine boot groups, eight PXE entries, active/pending BIOS, BMC information/time, FRU,
three distinct log services and tasks. Monitor uses three GETs including measured total
GPU watts (~1554 W); firmware show returns 81 lines with seven GETs.

Fan auto/max changed measured RPM and restored FullSpeed. QuietBoot staging changed
true→false→true with all 862 active/pending attributes restored. BF3 port 2 was preferred,
then both complete boot arrays were restored using the production CLI. FixedBootOrder
group labels change with the preferred port: PATCHing old labels returned 400.
Replan against current labels when restoring. HTTP 202/ResetRequired is staging,
not proof of a successful PXE boot.

SOL returned the matching host login prompt. Ctrl-] detached with exit 0 and restored
the free payload bitmap. No login or serial service changes were made.

## Virtual media failure

A text-only ISO failed through both an ephemeral HTTP port and existing HTTP port 80.
Both tasks ended in Connection Failure. Image retrieval and host visibility were not
verified. All three slots ended Inserted=false/NotConnected; temporary HTTP files were
removed. Slot 1 retains the test URL: Image PATCH is read-only and advertised EjectMedia
returns 404. Exact empty-URL restoration is incomplete. No BMC reset was attempted.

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
