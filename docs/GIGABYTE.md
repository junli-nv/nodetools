# Gigabyte 接口依据与验证范围

Gigabyte B300 HGX 与 GB300 NVL compute 分开注册。GB300 复用 NVIDIA NVL 计算托盘行为，
风扇在 Gigabyte 自己的实现中覆盖。库存示例和风扇操作见[命令参考](COMMANDS.md#gigabyte-b300-与-gb300-风扇)。

## Redfish 读取依据

来源为用户转发的[Gigabyte Redfish API Reference Guide](https://download.gigabyte.com/FileList/Manual/server_manual_redfish_v1.11.0.pdf?v=35d1968442675faf0934b5f634cc6313)。
文件名为 v1.11.0，封面标注 AST2600、Rev. 1.0。手册使用资源实例占位符；
实际实例由库存选择器和读取流程确定。

| 查询 | 手册章节与印刷页 | 现有入口 |
| --- | --- | --- |
| 组件固件清单 | 21-2，84 页；22-3，93 页 | `nodefw NODE show`、`nodeinventory NODE` |
| 机箱温度与风扇 | 10-1-4，37–38 页 | `nodetemp`、`nodeinlet`、`nodefan` |
| 机箱功耗与 PSU | 10-1-1，32–34 页 | `nodemon`、`nodepsu` |
| 独立传感器与 Grace 扩展 | 10-1-3，35–37 页；22-1-6，89 页 | 对应传感器读取及回退 |

固件查询保留设备实际报告的全部组件，不把 BIOS/BMC/GPU/NIC 的缺项补成成功数据。
沿用标准字段解析，保留零值、单位和健康状态；缺失指标按现有输出规则处理。
手册不指定本次服务器的资源实例、物理传感器数量或固件版本。

## 风扇依据与结果

B300 的 auto/max 来源于用户提供的厂商 RD 回复；GB300 的旧风扇实现归属已由用户校正。
两者分别保存参数和测试来源。`max` 保持全部 BMC 风扇手动满速，`auto` 恢复 FSC。

本次完成平台注册、精确命令与预览、错误处理和人工构造的标准 Redfish 数据回归。
测试数据不是实机快照。实机固件版本、完整传感器数量、实际端点和风扇控制效果待设备可用后验证。
既有 GB300 风扇验证结论保留原范围；未新增三角色或整机认证。

## 旧脚本复核补齐

逐项复核 Gigabyte 九个旧脚本，并横查八个旧 HGX 厂商目录中的 MAC 入口。
补齐 BMC MAC 子流程、GB300 的 Manager 派生风扇读取，以及 HGX 监控的 SYS_POWER 回退。
`nodemacs NODE` 默认返回主机及 BMC 接口，保留厂商字段和设备顺序。

HGX 监控优先使用有效的 Redfish 整机功耗，缺失时按旧脚本读取 `sdr get SYS_POWER`，
保留零值并要求瓦特单位。选择了 `system_id`、`manager_id` 或 `chassis_id` 时，
不使用无资源范围的主机 IPMI 回退。保留统一八列 CSV。
BIOS、启动顺序、主机 MAC 和日志查询使用显式资源选择；启动顺序沿用旧脚本完整 System GET。
显式选择 Manager 清日志时只操作该 Manager，不额外清主机 IPMI SEL。
本次只执行源码对照与离线回归，未操作真机。
