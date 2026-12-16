# GB300 validation history and product roles

Historical evidence context, not a new device report. [Documentation index](README.md).


SMC, Wistron and Lenovo are the previously validated GB300 system vendors;
other system vendors have not been validated by the operator.
Keep compute_tray, nvswitch_tray and powershelf under each vendor's
`vendors/<vendor>/nvl/gb300/`. Component suppliers are not separate system products.
Delta, LiteOn, Flex and Megmeet supply components; maintain independent product powershelf implementations,
while product entrypoints, role ownership and validation history stay under the GB model.

The [fixed migration baseline](NVL-VALIDATED-BASELINE.json) preserves existing role validation.
Historical development notes, inventory examples and commits establish Wistron with
Delta NVIDIA_PMC 3.1.6 and NVIDIA N5500_LD 88.0002.1961.
Continue recovering SMC/Lenovo association details. Missing historical detail is
not unverified hardware; retain previous conclusions without inventing bindings.
This baseline is not whole-model capability certification and expands no
model/firmware/action/backend evidence.

See the [SMC cluster sample](HARDWARE-VALIDATION.en.md#smc-gb300-20261216) for observed pairings.

## Inventory routing

Use the system owner in `oem`, `platform=nvl gpu=gb200` or `platform=nvl gpu=gb300` and an explicit `role`. The parser rejects `generation` and `product_vendor`. The table shows default Redfish selection without detected identity. RedfishDiscovery and ReadOnlyCompute indicate read-only fallback with no dedicated product implementation selected. NVOS uses a separate backend.

Wistron GB300 selects Delta and N5500 directly. SMC and Lenovo GB300 use available component evidence within their own product. Supported shelf implementations include Delta, LiteOn, Flex and Megmeet. An NVIDIA vendor string alone cannot establish N5500. Conflicting evidence blocks dedicated routing. The selector makes no requests. These offline results do not extend hardware certification.

| OEM | GPU | Compute | NVSwitch | PowerShelf |
|---|---|---|---|---|
| aivres | gb200 | AivresNvl | RedfishDiscovery | RedfishDiscovery |
| aivres | gb300 | AivresNvl | RedfishDiscovery | RedfishDiscovery |
| dell | gb200 | DellNvl | RedfishDiscovery | RedfishDiscovery |
| dell | gb300 | DellNvl | RedfishDiscovery | RedfishDiscovery |
| hpe | gb200 | HpeGb200 | RedfishDiscovery | RedfishDiscovery |
| hpe | gb300 | HpeGb300 | RedfishDiscovery | RedfishDiscovery |
| inventec | gb200 | Inventec | RedfishDiscovery | RedfishDiscovery |
| inventec | gb300 | Inventec | RedfishDiscovery | RedfishDiscovery |
| kaytus | gb200 | KaytusNvl | RedfishDiscovery | RedfishDiscovery |
| kaytus | gb300 | KaytusNvl | RedfishDiscovery | RedfishDiscovery |
| lenovo | gb200 | ReadOnlyCompute | RedfishDiscovery | RedfishDiscovery |
| lenovo | gb300 | LenovoNvl | RedfishDiscovery | RedfishDiscovery |
| nvidia | gb200 | NvidiaNvl | RedfishDiscovery | RedfishDiscovery |
| nvidia | gb300 | NvidiaNvl | NvidiaN5500 | RedfishDiscovery |
| smc | gb200 | SmcNvl | RedfishDiscovery | RedfishDiscovery |
| smc | gb300 | SmcGb300 | RedfishDiscovery | RedfishDiscovery |
| wistron | gb200 | Wistron | RedfishDiscovery | RedfishDiscovery |
| wistron | gb300 | WistronGb300 | NvidiaN5500 | DeltaPowerShelfGb300 |
| wiwynn | gb200 | WiwynnNvl | RedfishDiscovery | RedfishDiscovery |
| wiwynn | gb300 | WiwynnNvl | RedfishDiscovery | RedfishDiscovery |

The original migration recorded unavailable environments. Reuse its snapshots, NVOS and control evidence without requiring repeated historical acceptance. Later evidence includes SMC field checks on 2026-12-16, Wistron bulk reads on 2026-12-14 and rack-level retests on 2026-12-16; see [hardware records](HARDWARE-VALIDATION.en.md). Lenovo retains its prior role checks without a new retest in this round. The historical availability note neither negates later evidence nor establishes present device access.
New or previously uncovered functionality has independent status without negating
past validation. Audit original records, product roles, actual implementations and
regressions together; class/test counts alone are insufficient.
