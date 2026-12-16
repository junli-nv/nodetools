# GB300 历史验证与产品角色

本文件说明 GB300 历史验证范围及产品角色归属。[文档索引](README.md)。


已保留 GB300 三角色历史验证的产品厂商为 SMC、Wistron、Lenovo。Gigabyte 的实现及独立风扇依据见文末，验证范围分别记录。
三家的 compute_tray、nvswitch_tray、powershelf 均必须保留在各自
`vendors/<vendor>/nvl/gb300/` 下，不把组件供应商另列成整机产品。
Delta、LiteOn、Flex、Megmeet 是组件供应商；各产品的完整 powershelf 实现独立维护，
实际产品入口、角色归属和历史验证记录必须留在对应 GB 型号中。

[固定迁移基线](NVL-VALIDATED-BASELINE.json)记录三家既有角色验证事实。
Wistron 已从原开发记录、库存示例和历史提交找回 Delta NVIDIA_PMC 3.1.6、
NVIDIA N5500_LD 88.0002.1961 的配套关系。SMC、Lenovo 的未恢复明细继续追溯；
既有角色验证结论继续有效，尚缺的组件配套明细须依据原始记录补充。
该基线记录角色级历史验证；逐能力验收按型号、固件、动作和后端分别维护。

本集群 SMC 配套关系见[只读抽查](HARDWARE-VALIDATION.md#smc-gb300-20261216)。

## 清单分派

`oem` 填整机厂商，`platform=nvl`，建议填写 `gpu=gb200` 或 `gpu=gb300`，显式填写 `role`。拒绝 `generation` 和 `product_vendor`。下表记录未取得硬件身份时的默认 Redfish 分派。RedfishDiscovery 和 ReadOnlyCompute 表示只读回退，未选用专用实现。NVOS 使用独立后端。

Wistron GB300 直接选 Delta 和 N5500。SMC、Lenovo GB300 按已有组件证据在本机型内选择，电源架实现包括 Delta、LiteOn、Flex 和 Megmeet。仅有 NVIDIA 厂商名不足以确认 N5500。身份冲突时停止专用分派。选择器本身不增加请求。表中结果来自离线验证，不扩大实机认证范围。

| OEM | GPU | Compute | NVSwitch | PowerShelf |
|---|---|---|---|---|
| aivres | gb200 | AivresNvl | RedfishDiscovery | RedfishDiscovery |
| aivres | gb300 | AivresNvl | RedfishDiscovery | RedfishDiscovery |
| dell | gb200 | DellNvl | RedfishDiscovery | RedfishDiscovery |
| dell | gb300 | DellNvl | RedfishDiscovery | RedfishDiscovery |
| gigabyte | gb200 | ReadOnlyCompute | RedfishDiscovery | RedfishDiscovery |
| gigabyte | gb300 | GigabyteGb300 | RedfishDiscovery | RedfishDiscovery |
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

原迁移阶段记录三家旧实机环境不可用，迁移仍须复用既有样本、NVOS 与控制记录，不要求重做历史验收。此后已有 SMC 2026-12-16 抽查、Wistron 2026-12-14 批量及 2026-12-16 单柜复测，见[实机记录](HARDWARE-VALIDATION.md)。Lenovo 的旧角色验证继续保留，尚无本轮新增实测。设备可访问性以执行任务时的连接状态为准；各次验证按日期独立记录。
新增功能及原记录未覆盖的能力单独记录验证状态，既有验证结论按原范围保留。
迁移须逐项核对原验证记录、产品角色入口、实际组件实现及回归结果。


## Gigabyte GB300 计算托盘实现

Gigabyte GB300 compute 复用 NVIDIA NVL 行为，风扇由自己的配置覆盖。
用户已将旧 Gigabyte 风扇实现校正到该托盘。
库存使用 `oem=gigabyte platform=nvl gpu=gb300 role=compute`。
本次注册和离线风扇回归不新增硬件认证；NVSwitch、电源架保持未绑定状态。
