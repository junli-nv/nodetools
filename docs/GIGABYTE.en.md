# Gigabyte interface sources and validation scope

Gigabyte B300 HGX and GB300 NVL compute have separate registrations.
GB300 reuses NVIDIA NVL compute behavior with Gigabyte-owned fan controls.
See [commands](COMMANDS.en.md#gigabyte-b300-and-gb300-fans) and inventory.example.ini.

## Redfish reference

The operator supplied the [Gigabyte Redfish API Reference Guide](https://download.gigabyte.com/FileList/Manual/server_manual_redfish_v1.11.0.pdf?v=35d1968442675faf0934b5f634cc6313).
Its filename is v1.11.0; the cover identifies AST2600, Rev. 1.0.
Resource instances are placeholders, resolved by inventory selectors and the read workflow.

| Query | Sections and printed pages | Commands |
| --- | --- | --- |
| Component firmware | 21-2, p.84; 22-3, p.93 | `nodefw NODE show`, `nodeinventory NODE` |
| Temperature/fans | 10-1-4, pp.37–38 | `nodetemp`, `nodeinlet`, `nodefan` |
| Power/PSUs | 10-1-1, pp.32–34 | `nodemon`, `nodepsu` |
| Sensors/Grace extensions | 10-1-3, pp.35–37; 22-1-6, p.89 | Sensor reads and fallbacks |

Preserve every reported firmware component, zero readings, units and health.
Missing BIOS/BMC/GPU/NIC entries remain missing. The guide supplies no deployment-specific
instance IDs, physical sensor counts or firmware versions.

## Fan sources and results

B300 auto/max follow the operator-provided RD procedure. The operator corrected the
legacy Gigabyte fan implementation to GB300. Profiles and provenance remain separate.
Max holds all BMC fans at manual full speed; auto restores FSC.

This change validates routing, exact commands, preview, failures and synthetic standard-schema
responses. Samples are not hardware captures. Actual firmware, complete sensor counts,
endpoints and control behavior await hardware. Preserve earlier GB300 fan validation
within its original scope; no additional whole-system or three-role certification is claimed.

## Legacy read review

Compared all nine Gigabyte scripts and cross-checked MAC workflows from eight HGX vendor directories.
Restored the BMC MAC subflow, GB300 Manager-derived fan reads and the HGX SYS_POWER fallback.
`nodemacs NODE` returns host and BMC interfaces by default, retaining OEM fields and device order.

Prefer valid Redfish system power. If absent, read legacy `sdr get SYS_POWER`, retain zero
and require watts. Explicit system, manager or chassis selectors disable the unscoped host-IPMI fallback.
Retain the unified eight-column CSV. BIOS, boot order, host MAC and logs honor resource selection.
Boot order uses the legacy full System GET. A selected Manager log clear does not clear host IPMI SEL.
This review uses source comparison and offline regressions, with no hardware operations.
