# Hardware evidence / 厂商与机型资料

按厂商、generic/hgx/nvl、具体机型组织 BIOS 资料和 Redfish 响应。
NVL 进一步区分 compute_tray、nvswitch_tray、powershelf。
同一机型的 bios-profiles 和 redfish-archives 放在同一个机型目录中。

- [总索引](MANIFEST.json) 使用 schema 3，引用各机型/角色的 schema 2 Redfish 索引。
- 每个 redfish-archives/MANIFEST.json 只索引本目录的型号、固件与详细清单。
- 详细清单保留原采集范围、精确请求、回放、missing_archives 和 replay_gaps。
- samples[].file 和 SHA256SUMS 均相对各自 redfish-archives 目录；文件名不变。
- BIOS JSON 保留当前/pending、registry、控制与生效记录，各有独立适用范围和校验和。
- source_oem 是原样本实报组件厂商；product_vendor 仅记录已找回的产品归属。
  未知配套的 LiteOn/NVIDIA 源样本保留来源厂商分类，不因此宣称独立整机产品或任何整机绑定。
  Wistron GB300 的已知 Delta 配套归入 Wistron 的 powershelf 资料。
- 历史记录和原始响应不能随目录整理改变；迁移以逐文件 SHA256 和所有严格回放验证。
- SMC/Wistron/Lenovo GB300 的历史验收按 ../NVL-VALIDATED-BASELINE.json 保留；
  迁移复用已有实测证据；后续 SMC/Wistron 复核见[实机记录](../HARDWARE-VALIDATION.md)。既有验证结论按原范围保留，缺少的配套明细继续追溯。
- 只读样本用于验证读取行为；控制效果须有独立实机记录。部分归档须明确覆盖范围及剩余缺口。
- SMC 2026-12-16 的范围限定补样另见 [field fixtures](../../tests/fixtures/smc_gb300_20261216/README.md) 与[实机范围](../HARDWARE-VALIDATION.md#smc-gb300-20261216)。补充样本按各自覆盖范围引用，主归档缺口继续单独跟踪；不同设备和异常状态分别保存。

From the repository root: python3 -m pytest -q and git diff --check.
Within each evidence directory: sha256sum -c SHA256SUMS.

## Product model / 产品型号

目录采用稳定产品型号；BMC 原始上报型号、BIOS/BMC 版本和配置分别保存在证据/清单中。同一机型下保留多固件样本，不按固件拆目录。product_model 是产品名称，model 保留原证据实报身份。KR9288-X3 目录保留原完整型号文件名与响应，以便追溯；实际产品差异不能机械裁掉。
