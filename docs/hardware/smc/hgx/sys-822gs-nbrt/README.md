# Supermicro HGX B200 / SYS-822GS-NBRT

[English](README.en.md) · [平台索引](../../../../README.md) · [实机记录](../../../../HARDWARE-VALIDATION.md)

本页适用 BMC 01.07.07.00、BIOS 1.5 的单机复验。整机认证未完成。
库存使用 `oem=smc platform=hgx gpu=b200 role=compute`；不将 B300 的验证转用于 B200。

| 范围 | 已验证结果 |
| --- | --- |
| 传感器 | 5 组聚合风扇 RPM、6 个物理 PSU、44 项温度、1 项进风；缺席 SSD 温度保留 NA |
| 监控 | Thermal、Power、HGX TotalGPU 三次 GET；GPU 总功耗约 1554 W，非功率上限 |
| 清单 | 42 个详细硬件资源、8 张 GPU；固件查询 81 行、7 次 GET |
| MAC | 保留 15 行及设备顺序，其中 12 个物理口；不丢弃 Down、零地址、虚拟口 |
| 管理 | 启动顺序、8 个 PXE 项、BIOS 当前/待生效、BMC 信息/时间、FRU、三处日志和任务查询 |
| 风扇控制 | auto/max 已改变实际 RPM，恢复原 FullSpeed |
| BIOS | QuietBoot 暂存 true→false→true；862 项当前和待生效属性恢复 |
| PXE | BF3 端口 2 优先后恢复端口 1；9 组启动项和 8 个网络项完整恢复 |
| 控制台 | SOL 收到匹配主机名的登录提示；Ctrl-] 退出成功，占用位恢复空闲 |

## 变更与恢复

BIOS 暂存使用 `nodebios NODE --set QuietBoot=false`，按保存的原值恢复。
本次没有执行 base/opt、生效重启或 OS 性能验证；既有优化生效证据见
[bios-profiles](bios-profiles/README.md)，其历史范围单独保留。

PXE 使用 `nodenetboot NODE prefer --slot 9 --port 2 --family ipv4`，
恢复时按当时完整基线重新规划。FixedBootOrder 的组名随首选端口变化；
直接 PATCH 旧组名会返回 400。本次用生产 CLI 基于当前组名恢复成功。
HTTP 202/ResetRequired 表示暂存受理，不能据此宣称实际 PXE 启动通过。

## 虚拟介质未通过

仅含文本的 ISO，分别测试临时端口和现有 HTTP 80 服务，两次任务均以
Connection Failure 结束，未确认 BMC 取回镜像或主机可见。
三个槽位最终均 Inserted=false、NotConnected，临时 HTTP 文件已删除。
槽位 1 仍保留测试 URL：Image PATCH 返回只读错误，公开 EjectMedia 动作返回 404。
因此精确恢复为空 URL 尚未完成；不能把配置 URL 当作挂载成功。
未执行 BMC 重置来清理。

## 证据与边界

[Redfish 清单](redfish-archives/MANIFEST.json)索引 139 条成功资源及逐资源采集时间，
覆盖上述查询依赖、BIOS registry、固件分页和介质状态；属于范围快照，不是全树备份。
历史异常样例独立保留，活动样例的旧版本由 previous_capture 追溯。

[OS 补充资料](os-evidence/inventory.json)通过 VPD 序列号关联 8 张 CX7 和 1 张 BF3，
补齐完整 PCI 地址；另存 4 个物理以太网口的永久 MAC、8 张 GPU 的功耗与上限。
OS 来源单列，普通 BMC 命令不依赖 OS SSH。两类功耗非同步采样，未做负载验收。

本次 OS boot ID 未变。电源仅查 On；未做关机、循环电源、固件写入及重启后的
BIOS/PXE 激活验证。物理批量验收的历史失败未在本次单机复验中关闭。
