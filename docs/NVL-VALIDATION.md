# GB300 历史验证与产品角色

本文件解释历史证据范围，不是新增实机核查报告。[文档索引](README.md)。


已验证的 GB300 产品厂商为 SMC、Wistron、Lenovo；其他整机厂商尚未由用户验证。
三家的 compute_tray、nvswitch_tray、powershelf 均必须保留在各自
`vendors/<vendor>/nvl/gb300/` 下，不把组件供应商另列成整机产品。
Delta、LiteOn、Flex、Megmeet 是组件供应商；各产品的完整 powershelf 实现独立维护，
实际产品入口、角色归属和历史验证记录必须留在对应 GB 型号中。

[固定迁移基线](NVL-VALIDATED-BASELINE.json)记录三家既有角色验证事实。
Wistron 已从原开发记录、库存示例和历史提交找回 Delta NVIDIA_PMC 3.1.6、
NVIDIA N5500_LD 88.0002.1961 的配套关系。SMC、Lenovo 的未恢复明细继续追溯；
“历史资料待找回”不等于“未验证”，不得删除既有结论，也不猜测具体绑定。
该基线不是逐能力整机认证报告，不扩展现有型号/固件/动作/后端证据。

运行时 `product_vendor` 表示整机产品归属，`oem` 仍表示实际被管理组件的厂商。
例如 Wistron GB300 电源架配置 `product_vendor=wistron`、`oem=delta`；
NVSwitch 使用 `product_vendor=wistron`、`oem=nvidia`。
产品入口按实际组件身份复用现有实现，不从计算托盘厂商猜测组件。
选择器注册只代表代码可选，不代表每个供应商变体都在该整机中实测过。

三家原实机环境已不可用，整改复用既有样本、NVOS 记录和控制记录离线回归，
核对原路径、完整读数、动作及恢复语义；不得将重做实机验证作为迁移前提。
新增功能或原记录未覆盖的能力保留独立状态，不能据此否定已有验证。
迁移必须对照“原验证记录→产品角色入口→实际组件实现→回归结果”，不能只数类和测试。
