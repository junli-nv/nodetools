# nodetools 用户手册

第一次使用请先看[安装和配置](../README.md)。

- [Dell PowerEdge XE9780：从新机到 PXE 装机](DELL-XE9780.md)
- [跨厂商命令参考](../docs/COMMANDS.md)

## 按设备找操作

在仓库根目录执行。将 NODE 换成清单内的单台节点名，SHELF 和 SWITCH 分别对应电源架和交换机。先看[支持目录](../docs/SUPPORTED_PLATFORMS.md)中的平台、角色、型号和固件。下面的命令只读或预览，不会下发电源动作。

| 厂商与设备 | 我要解决的问题 | 先执行 | 如何判读和继续 |
|---|---|---|---|
| Dell XE9780 | 已改 BIOS，为什么还没生效 | `./nodebios NODE pending` 和 `./nodebios NODE jobs` | 已 Scheduled 就核对原任务。尚无作业时先看[如何提交](DELL-XE9780.md#已有-bios-暂存配置时如何提交)。BF3 OnReset 走独立流程 |
| NVIDIA DGX B300 | 检查虚拟化和 CPU 配置 | `./nodebios NODE opt --dry-run` | 对照当前值与目标值。01.01.44 的 base、opt 只支持预览，不执行 Dell apply |
| NVIDIA DGX B300 | 准备挂载 NFS ISO | `./nodevm NODE status` | 先记录服务和已有槽位。按[挂载与恢复](../docs/COMMANDS.md#dgx-b300-nodevm)核对完整 URL，避免弹出他人的镜像 |
| NVIDIA DGX B200 | 维护前盘点固件 | `./nodefw NODE show` | 核对实际型号与组件版本，缺项时暂停升级。B300 的介质验收不能套用 |
| Supermicro HGX B200/B300 | 风扇读数为空 | `./nodepower NODE status --backend redfish` 和 `./nodefan NODE check` | 先区分开关机，再按槽位核对 Absent 和转速，不能把 NA 当零转速 |
| Aivres / KAYTUS KR9288 | 查远程介质是否还占用 | `./nodevm NODE status` | OEM HTTP 500 或插入状态未知时保留错误，先核实槽位，不能判定已弹出 |
| HPE DL325 Gen10 Plus / DL380 Gen11 | 核实单电源模块读数 | `./nodepsu NODE --details` | 核对在位状态和输出功率。缺少输入功率时不要推算效率 |
| Gigabyte B300 / GB300 | 调整风扇前检查设备 | `./nodefan NODE status` | 确认机型和单位后看[风扇操作](../docs/COMMANDS.md#gigabyte-b300-与-gb300-风扇)，不要跨平台照搬模式 |
| Lenovo / Wistron / SMC GB300 | 机柜供电异常来自哪一层 | `./nodepsu NODE`、`./nvswpsu SWITCH`、`./pspsu SHELF` | 按清单角色分别查。托盘 HSC 是直流输入，不能代表整架交流供电。参考[机柜记录](../docs/NVL-VALIDATION.md) |
| Delta / Lite-On 电源架 | 某个模块读数缺失 | `./pspsu SHELF --details` | 按实装数量检查槽位，区分缺模块、空响应和认证失败。供应商不替代整机厂商 |
| NVIDIA Q3400 | 健康检查正常但有历史温度告警 | `./ibswhc SWITCH` 和 `./ibswmon SWITCH` | 对比当前两侧温度、风向和历史告警，PSU-Status 数值含义待核实 |

其他只有发现入口的厂商，先用 `./nodetools inventory platforms --oem 厂商标识` 查注册范围。对照[现场记录](../docs/HARDWARE-VALIDATION.md)确认控制操作是否经过验证。没有匹配样本时先保留型号和只读结果，不套用其他厂商的写入流程。
