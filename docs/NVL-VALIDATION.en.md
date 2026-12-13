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

`product_vendor` records the system product owner; `oem` remains the managed
component's actual supplier. A Wistron GB300 shelf uses product_vendor=wistron,
oem=delta; its switch uses product_vendor=wistron, oem=nvidia.
Resolve product roles using actual component identity, never compute-vendor guesses.
Selectable code variants do not assert that every supplier was tested in that product.

The three original hardware environments are unavailable. Reuse saved snapshots,
NVOS and control records offline to regress exact requests, complete readings,
actions and restoration. Do not require repeated hardware validation for migration.
New or previously uncovered functionality has independent status without negating
past validation. Audit original records, product roles, actual implementations and
regressions together; class/test counts alone are insufficient.
