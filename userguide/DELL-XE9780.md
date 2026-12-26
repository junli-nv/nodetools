# Dell PowerEdge XE9780 快速用户手册

第一次使用时，先在管理机上进入 nodetools 目录。运行 `./nodelist --long` 查看已经配置的服务器名称和管理地址。找不到目标机器时，先请管理员核对 inventory.ini。

下文用 `dell01` 代表一台服务器，`dell01,dell02` 代表两台。请换成上一步查到的名称。多个名字用英文逗号隔开，中间不加空格。先在一台机器上确认结果，再考虑批量操作。按下表选择要做的事，不必从头执行到尾。

## 从新机到 PXE 装机

目标是让第一台服务器从指定网口收到安装镜像。下面以 Slot 6 的 BlueField-3（BF3）网卡为例。机箱插槽、网口和启动编号以自己的机器为准。

| 顺序 | 做什么 | 什么时候继续 |
|---|---|---|
| 1 | [准备管理机](#准备管理端和节点列表)，再[核对到货清单](#到货后先检查什么) | 节点、iDRAC 地址、序列号与工单一致，硬件告警已核实 |
| 2 | [检查管理通道](#新机-ipmi-初始化与验收) | iDRAC 是服务器的管理控制器。确认 Redfish 可访问，若要用 IPMI 或串口，再单独验证 IPMI |
| 3 | 按部署要求[预览 BIOS](#要不要改-bios-性能设置) | 没有性能配置要求就跳过。有待生效作业时先处理完再继续 |
| 4 | [确认网卡协议](#配置-pxe-前检查-bf3-端口协议) | 已是 Ethernet 且两个端口都有 MAC 就跳过切换。目标口要有链路 |
| 5 | [选择启动网卡](#设置网络启动优先级) | 只需网卡优先时直接预览 prefer。若要求开启全部四组 PXE 和 HTTP，先[初始化开关](#批量开启-pxe-和-http)并验收 |
| 6 | [验证实际装机](#怎样确认真的从网络启动了) | 控制台显示从目标口加载安装程序，装机服务记录的 MAC 一致 |

**第一次操作只选空闲测试机。** PXE 是从网络加载启动程序。提前请网络管理员确认目标口接入装机网络，DHCP 和启动文件服务就绪。自动装机可能覆盖磁盘，先确认机器和装机任务一一对应。

日常维护可直接跳到[电源操作](#关机重启还是重置管理卡)、[远程安装 ISO](#用虚拟光驱安装系统)、[批量操作](#一批机器如何只处理失败节点)或[故障速查](#故障速查)。

## 已经知道要做什么

| 目标 | 操作 | 完成标志 |
|---|---|---|
| 管理通道 | [单机核查](#新机-ipmi-初始化与验收) → [批量配置](#批量配置-idrac-和-ipmi) | 显式通过 IPMI 读到 On 或 Off |
| 提交 BIOS 暂存项 | [判断是否需要 apply](#已有-bios-暂存配置时如何提交) | 核对作业编号和 Scheduled 状态 |
| 开启启动设备 | [PXE 与 HTTP 初始化](#批量开启-pxe-和-http) | 各四项 Enabled，无待生效变更 |
| 切换网口 | [BF3 端口协议](#配置-pxe-前检查-bf3-端口协议) | 双口 Ethernet、无 Pending、两个有效 MAC |
| 固定首选网卡 | [网络启动顺序](#设置网络启动优先级) | 第一项的协议、端口和 MAC 符合预期 |
| 只进一次 BIOS | [临时启动](#临时进入-bios-和持续网络启动) | 下次重启进入 Setup |

## 准备管理端和节点列表

在管理端检查 RACADM。仅缺失时以 root 在 Ubuntu 24.04 amd64 执行安装。下载受限时可在 --install 后指定与脚本校验值匹配的本地归档路径。

~~~bash
bash nodetools_runtime/oem/vendors/dell/hgx/ins-racadm.sh --check
~~~

~~~bash
bash nodetools_runtime/oem/vendors/dell/hgx/ins-racadm.sh --install
~~~

先试一条只读命令，查看服务器是否开机。

~~~bash
./nodepower dell01 status --backend redfish
~~~

看到 `On` 表示已开机，`Off` 表示已关机。两者都说明管理接口能返回电源状态。批量查询时，每行开头是对应的节点名。

~~~bash
./nodepower dell01,dell02 status --backend redfish
~~~

## 到货后先检查什么

**先确认机器身份。** 把序列号与机箱标签、交付清单对上。名称或地址不符时停止写入。

~~~bash
./nodebmc dell01 info
./nodefru dell01
./nodeinventory dell01 --details
./nodeinventory dell01 --gpu
./nodefw dell01 show
~~~

按交付清单核对型号、GPU 数量和序列号。记录 BIOS、iDRAC 和网卡的版本。没有返回某个组件时先查 iDRAC 硬件清单，不要把空值直接当成硬件缺失。当前工具未注册 XE9780 固件升级，以上命令只做盘点。

**再查散热、供电和历史告警。**

~~~bash
./nodefan dell01 check
./nodepsu dell01 --details
./nodepsu dell01 policy
./nodeinlet dell01
./nodetemp dell01
./nodeeventlog dell01
~~~

逐槽核对风扇、电源的实装数量和健康状态，确认冗余策略符合现场要求。遇到 Critical、风扇异常或温度超限，先保留日志并核对当前电源状态。关机时部分传感器可能没有读数。

**核对时钟。** 日志时间有偏差时先对照时区和现场授时服务。

~~~bash
./nodebmc dell01 time
~~~

若由 NTP 自动授时，请在 iDRAC 检查时间服务器。只有允许手动校时才用下面的单机命令。示例日期必须换成操作当时的准确时间和时区，随后再查一次。手动校时不会配置 NTP。

~~~bash
./nodebmc dell01 time --set '2026-12-22T09:30:00+08:00'
./nodebmc dell01 time
~~~

## 要不要改 BIOS 性能设置

仅做 PXE 装机可跳过本节。工具会检查 XE9780 身份、Intel 处理器、NUMA 设置和 BIOS 公布的选项，不再限定某个 CPU 型号或 BIOS 版本。新版本先在一台机器上预览。出现 conflicting pending BIOS settings 时，先查下面的 pending，找原操作人确认，切勿直接覆盖。不同版本的实际写入和重启效果仍需单独验收。

~~~bash
./nodebios dell01 status
./nodebios dell01 pending
./nodebios dell01 base --dry-run
./nodebios dell01 opt --dry-run
~~~

| 预设 | 将要修改什么 |
|---|---|
| base | 开启超线程，使用全部核心，关闭 SNC、跨节点内存交织、虚拟 NUMA 和 CPU 虚拟化，关闭 F1/F2 错误暂停，启用 4 个 PXE 和 4 个 HTTP 启动项，统一内存模式、巡检和刷新率，保留现有性能策略 |
| opt | 包含 base 的 21 项设置，额外配置 15 项性能参数。直接执行 opt 即可 |

先用 XE9780 专用的只读命令对照 OPT。将 dell01 换成清单中的节点名。

```bash
./nodebios dell01 opt-check
```

Current 是生效值，Pending 是待生效值，Target 是目标值。MATCH 表示已符合，PENDING 表示待生效值符合，DIFF 表示当前值不同。HIDDEN 和 UNKNOWN 无法确认，READONLY 表示固件标记只读。CONFLICT 时先核对 pending 和 jobs。PENDING 不代表已经排期。原有 check 仍显示状态。

标记为 AUDIT_ONLY 的参数只对照，不写入。参考值为 IntelTxt=Off、ControlledTurbo=Disabled，计算和 I/O 的 Uncore 均为 ManualUFS、1.6GHz。

内存巡检、刷新率和预取等可选设置在固件无法验证写入条件时会提示 skipped。检查结果显示 DIFF 时先看 opt --dry-run。已有排期时先查 jobs，避免重复提交。LLC 预取关闭是 Neysa 的一致性选择，未验证 DeepSeek 性能收益。两个预设均保留时区、SST 档位、启动接口和顺序、BF3 模式及存储配置。不会自动重启。

`base` 和 `opt` 都设置 `MadtCoreEnumeration=Linear`，让 BIOS 先枚举同一插槽的核心。用 `./nodebios dell01 status` 查看当前电源、处理器、内存和启动四组可见设置。用 `./nodebios dell01 base --dry-run` 核对基础配置变更。修改 CPU 编号顺序后，需要应用 BIOS 作业并重启才会生效。重启后用 `lscpu -e=CPU,CORE,SOCKET,NODE` 复核绑核规则。

`base` 和 `opt` 都把 `CpuPaLimit` 设为 `Disabled`，解除旧版 Hyper-V 的 46 位物理地址限制。需要兼容旧版 Hyper-V 时，请先检查预览。Xeon 6767P 节点重启后用 `lscpu` 查看 `Address sizes`，预期为 `52 bits physical`。

`base` 和 `opt` 保留当前 Intel SST 档位，不修改 Dynamic SST 或 SST-BF。升级工具不会撤销已排期的作业。若 `pending` 中有 `ProcIssSetting`，请先用 `nodebios 节点名 jobs` 核对已有作业，避免重启时应用旧档位。

可以直接运行 `./nodebios dell01 opt --dry-run`，无需先执行 base。两个预设都会关闭 CPU 虚拟化。如果只想开启超线程，先核对其他变更。取消工作负载模板不会自动还原它以前改过的所有参数。只有 opt 会调整 LLC 预取。

| 基础参数 | base 和 opt 的目标值 | 用途和检查方法 |
|---|---|---|
| ErrPrompt | Disabled | 避免 POST 出错时停在 F1/F2。仍需查看 iDRAC 告警。 |
| NumberOfPxeDevices | 4 | 提供四个 PXE 逻辑启动位置。 |
| PxeDev1–4EnDis、HttpDev1–4EnDis | Enabled | 打开八个开关。用 netboot-stat 核对绑定，开关数量不代表物理端口数量。 |
| LogicalProc | Enabled | 开启超线程。用 lscpu 检查每核线程数。 |
| ProcCores | All | 使用全部处理器核心。 |
| CpuPaLimit | Disabled | 解除旧平台的物理地址位宽限制。 |
| MadtCoreEnumeration | Linear | 同插槽核心优先枚举。变更后复核 CPU 绑核列表。 |
| SubNumaCluster | Disabled | 避免在插槽内进一步划分 NUMA 域。 |
| NodeInterleave | Disabled | 保留各 NUMA 节点的内存局部性。 |
| VirtualNuma | Disabled | 关闭虚拟 NUMA 划分，重启后用 lscpu 核对拓扑。 |
| ProcVirtualization | Disabled | 关闭 CPU 虚拟化。需要运行虚拟机时先核实要求。 |
| MemOpMode | OptimizerMode | 使用内存优化模式，先确认冗余需求。 |
| MemPatrolScrub | Standard | 使用标准后台内存巡检策略。 |
| MemRefreshRate | 1x | 使用标准内存刷新倍率。 |

| 仅 opt 追加的参数 | 目标值 | 用途和检查方法 |
|---|---|---|
| WorkloadProfile | NotConfigured | 取消固件工作负载模板，不会自动恢复模板改过的每一项。 |
| SysProfile | Custom | 允许逐项配置电源策略。部分参数需等切换生效后再检查。 |
| WorkloadConfiguration | Balance | 使用均衡负载配置，和 WorkloadProfile 是两个独立字段。 |
| ProcPwrPerf | OsDbpm | 由操作系统管理 CPU 性能策略。用 cpupower frequency-info 核对驱动。 |
| ProcTurboMode | Enabled | 允许睿频，实际频率受负载、温度和功耗限制。 |
| ProcC1E、ProcCStates | Enabled | 保留空闲节能状态，训练时可在操作系统中单独测试唤醒延迟。 |
| MonitorMwait | Enabled | 允许操作系统使用 MONITOR/MWAIT 等待机制。 |
| MemFrequency | MaxPerf | 使用硬件支持的最高性能内存频率策略。 |
| EnergyEfficientTurbo | Disabled | 关闭节能型睿频策略，保留睿频功能。 |
| CpuInterconnectBusLinkPower | Disabled | 关闭处理器互连链路节能，可能增加空闲功耗。 |
| PcieAspmL1 | Disabled | 关闭 PCIe L1 链路节能，减少退出低功耗状态的等待。 |
| LlcPrefetch | Disabled | 关闭末级缓存预取。更改前后用同一负载比较吞吐和延迟。 |
| LatencyOptimizedMode | Enabled | 开启延迟优化，可能使能效偏好字段隐藏。 |
| EnergyPerformanceBias | MaxPower | 性能优先。隐藏时无法确认实际值，不能按匹配处理。 |

如果预览中出现 MemOpMode 的 change 或 pending，请先确认机器是否需要内存镜像或备用内存。切换到 Optimizer Mode 可能取消原有冗余保护。需要保留冗余时，请停止操作。已经是 Optimizer Mode 的机器不会重复写入该项。

执行 base 不会撤销已生效的性能设置。如果有性能参数待生效，base 会报告冲突。请核对 pending 和 jobs，避免把旧作业一并提交。OS DBPM 不保证 Linux 加载 intel_pstate。内存频率由硬件决定。

这两个预设要求 UEFI。关闭 F1/F2 错误暂停后，仍要查看 iDRAC 硬件告警。此设置不会修复 PCIe 降速，也不能绕过所有启动故障。

重启生效后，用 `./nodebios dell01 netboot-stat` 检查 8 个开关。预设保留网卡绑定和启动顺序，多个启动项可能仍指向同一网口。若要从 Slot 6 启动，先运行 `./nodenetboot dell01 prefer --slot 6 --dry-run` 预览。

`change` 表示需要修改，`matched` 表示已符合目标，`pending` 表示已经暂存。固件不支持低延迟模式或该项无法修改时，`opt` 会显示 `skipped` 和原因，继续检查其他项目。必需项不满足时停止写入。切换到 Custom 时，工具会尝试同时暂存 OS DBPM。能耗偏好只有在当前模板允许且字段可写时才直接设置。低延迟模式可能隐藏 EnergyPerformanceBias，隐藏时无法确认 MaxPower。ControlledTurbo 是另一个选项，切换到 OS DBPM 时固件可能将其显示为 Disabled，这不代表睿频已关闭。

如果暂存后报错，先运行 `./nodebios dell01 pending` 逐项核对。暂存可能已经部分成功。不要盲目重试或直接重启。

运行虚拟机或依赖 CPU 虚拟化时先确认业务要求。两条预览都不会写入。若部署方案明确要求 base，且没有其他待生效配置，才执行下面的命令。

~~~bash
./nodebios dell01 base
./nodebios dell01 pending
~~~

要求 opt 时把第一条中的 base 换成 opt，二选一。然后按[提交和重启](#已有-bios-暂存配置时如何提交)操作。启动后重新运行所选预设的 `--dry-run`，检查必需项是否均为 `matched`，并复核 `skipped` 项，尤其是 `LogicalProc` 是否为 `Enabled`。配置已生效不代表性能提升，按实际负载验证。

确认 BIOS 作业完成后，登录计算节点检查 Linux 调频驱动。

~~~bash
cpupower frequency-info
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_driver
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors
lscpu
~~~

如果没有驱动或策略目录，继续检查内核启动日志和 BIOS 中的 CPU Power Management。显示驱动只说明 Linux 提供了调频接口，频率限制是否有效需要另行测量。

## 新机 IPMI 初始化与验收

先选择一台新机。管理端到 iDRAC 的 UDP 623 请求和回程应可通行。

### 1. 先判断是否需要修改

~~~bash
./nodebmc dell01 account list
./nodebmc dell01 ipmi
./nodepower dell01 status --backend redfish
./nodepower dell01 status --backend ipmi
~~~

IPMI 返回 On 或 Off 即通过电源状态查询。此时无需重设密码或重写开关，按需转到第 5 步验证 SOL。Redfish 成功只说明 HTTPS 管理可用。若 Redfish 也失败，先核对节点名、地址、路由和凭据。不要把 dell01 当实际节点名。

### 2. 核对账号与全局开关

已有 root 需为 Enabled。确需管理员权限并获授权后才执行第一条写入，它会同时设置角色、IPMI LAN 权限及账号 SOL。按用户名定位，避免把空槽 9 当成 root。第二条用于开启全局 IPMI LAN 和 SOL，保留原有通道权限上限。

~~~bash
./nodebmc dell01 account role root Administrator
./nodebmc dell01 ipmi --set enable
./nodebmc dell01 account list
./nodebmc dell01 ipmi
~~~

最后两条是回读。若启用命令末尾的电源查询失败，仍需回读开关，再查第 4 步。不要循环写入。

### 3. 仅在确需初始化本地密码时操作

若设备曾通过哈希配置导入账号，参见 [Dell KB 000178105](https://www.dell.com/support/kbdoc/en-us/000178105/idrac-ipmi-over-lan-connections-fail-after-importing-server-configuration-profile)。未收到通道能力应答时先排查网络。以下命令会修改 iDRAC 本地账号，即使输入相同密码也提交一次。预先确认备用管理通道。下面的 `ExampleOnly!42` 是虚构密码。请替换为你自己的密码，保留单引号。明文密码可能保存在终端历史和进程参数里，不要把含密码的命令或截图发给别人。

~~~bash
./nodebmc dell01 account password root 'ExampleOnly!42'
~~~

命令先验证新 Redfish 登录，再用同一凭据查询 IPMI。若提示 Redfish 已验证、IPMI 失败，不要重复改密。写入超时表示结果未知，先查 iDRAC 日志和登录状态。同值密码登录成功不能单独证明写入。工具不会修改清单，仅在实际凭据变化时同步。看到 `password PATCH not confirmed` 时，先确认新密码能否登录，避免反复提交。

### 4. RMCP+ 会话失败时定位

以下是给网络管理员的排查步骤。把 `192.0.2.10` 换成这台机器的 iDRAC 地址。在另一个终端运行下面两条命令，15 秒内回到原终端执行第 5 步的 IPMI 查询。

~~~bash
ip route get 192.0.2.10
timeout 15 tcpdump -nn -q -i any "udp and host 192.0.2.10 and port 623"
~~~

| 观察结果 | 处理 |
|---|---|
| 无出站请求 | 查本机工具、路由、出站规则及命令错误 |
| 只有出站请求，通道能力查询无应答 | 以相同时间、源地址和源端口在网关与 BMC 接入侧核对。请求未到查转发和 ACL。请求已到但无响应查 iDRAC 服务与策略。应答已发出查回程和 NAT。 |
| 有双向报文，明确返回认证或权限错误 | 核对对应用户、通道权限、IPMI 凭据和 iDRAC 日志。依据协商报错检查加密套件。 |
| 仅 SOL 失败 | 先确认 IPMI 状态查询通过，再检查全局 SOL、账号 SOL、会话占用和主机串口输出。 |

旧脚本的 RACADM 设置为 iDRAC.IPMILan.Enable=1、iDRAC.IPMILan.PrivLimit=4，后者是全局管理员权限上限。不要默认提升所有节点的权限。Users.2.ProtocolEnable 在本次注册表中指 SNMPv3，不控制 IPMI。

### 5. 验收

~~~bash
./nodepower dell01 status --backend ipmi
~~~

仅在状态查询通过并确认没有占用其他控制台时，执行下列交互命令。确认收到目标主机串口输出，按 Ctrl-] 退出，核实会话已释放。不要强制关闭他人会话。

~~~bash
./nodeconsole dell01 open
~~~


参考 [Dell iDRAC10 用户指南](https://www.dell.com/support/manuals/en-us/idrac10-lifecycle-controller-v3-xx-series/idrac10_1.30.xx_ug/Revision-history?guid=guid-9c3f29cc-789c-43e1-9423-c6d874934fa3&lang=en-us) 和 [1.30.65.51 发布说明](https://www.dell.com/support/manuals/en-us/idrac10-lifecycle-controller-v3-xx-series/idrac10_pub_rn_maj_1.30.65.51/iDRAC10-1306551-Release-Notes?guid=guid-d517bb2f-5a63-43b6-9912-c52ac57b0d47&lang=en-us)。

### 开关已经打开，为什么仍报错？

看到 IPMI LAN enabled and read back 表示开关已回读。看到 Redfish login verified 表示使用新密码登录成功。随后 IPMI 检查仍可能失败，先不要重复修改密码。

| 提示 | 下一步 |
|---|---|
| ipmitool not found | 在运行 nodetools 的管理机检查 ipmitool |
| timed out 或 deadline exceeded | 查看单节点时限和 UDP 623 的往返情况 |
| privilege insufficient | 查账号 IPMI 权限和通道权限上限 |
| authentication failed | 核对账号名与 IPMI 凭据 |
| RMCP+ session | 会话建立失败，单凭这条信息无法确定网络或密码哪一项出错 |

## 批量配置 iDRAC 和 IPMI

假设两台新机都要开通 IPMI。先查账号和开关。

~~~bash
./nodebmc dell01,dell02 account list
./nodebmc dell01,dell02 ipmi
~~~

仅对未开启 IPMI 的机器执行下面的命令。如果只有 dell02 需要开启，就把列表改为 dell02。

~~~bash
./nodebmc dell01,dell02 ipmi --set enable
~~~

只有管理员确认 root 需要提升权限时，才执行这一步。

~~~bash
./nodebmc dell01,dell02 account role root Administrator
~~~

如果两台都需要重设为同一密码，请先把示例密码换掉。此操作会修改 iDRAC 的 root 登录密码，命令可能留在历史记录中。已有正确密码时跳过。

~~~bash
./nodebmc dell01,dell02 account password root 'ExampleOnly!42'
~~~

最后检查每台机器是否都能通过 IPMI 返回 On 或 Off。失败时回到单机排查步骤，无需为此重启服务器。

~~~bash
./nodepower dell01,dell02 status --backend ipmi
~~~

## 已有 BIOS 暂存配置时如何提交

在 XE9780 上，apply 让 iDRAC 安排下次重启时执行的 BIOS 作业。它不会生成配置，也不会重启主机。先按来源决定下一步。

| 当前情况 | 下一步 |
|---|---|
| base 或 opt 后看到 Pending，尚无排期 | 预览并核实全部待生效值，只提交工具认可的变更 |
| netboot-init 或 prefer 已返回 Scheduled | 查原 JID，跳过 apply |
| bf3-eth 或 bf3-ib 显示 OnReset | 按 BF3 章节处理，跳过 BIOS apply |
| No pending changes | 无需创建作业 |
| Settings 与 Current 的启动顺序不同 | 单独核实该节点的全部启动项，不要给不同顺序的机器共用同一确认值 |

### 例一：我刚改了 dell01 的 BIOS，下一步做什么？

先看哪些值还没生效，再看是否已经有任务。第三条命令只预览，不会提交。

~~~bash
./nodebios dell01 pending
./nodebios dell01 jobs
./nodebios dell01 apply --dry-run
~~~

如果没有待生效的改动，停在这里。如果已显示 `Scheduled`，记下任务编号，跳过提交。如果看到陌生设置、报错或 Current 与 Settings 的顺序不同，先停下来核实。

确认只有自己要改的 BIOS 属性，而且没有已经安排的任务，再执行下面这一条。管理机需要安装 RACADM。

~~~bash
./nodebios dell01 apply
~~~

接着查看任务进度。

~~~bash
./nodebios dell01 jobs
~~~

例如 `JID_123456 Scheduled 0% OK` 表示任务已安排，正在等重启。无需等到 100% 才重启。确认业务已停止、允许断电后，才执行下面的命令。

~~~bash
./nodepower dell01 cycle --backend redfish
~~~

服务器启动完成后，检查同一任务是否显示 `Completed 100% OK`，再确认改过的值已经生效。

~~~bash
./nodebios dell01 jobs
./nodebios dell01 status
./nodebios dell01 pending
~~~

### 例二：两台机器都要提交怎么办？

先逐台看预览结果。

~~~bash
./nodebios dell01,dell02 apply --dry-run
~~~

两台都已核对后再提交。如果只有一台需要提交，只写那台的名称。

~~~bash
./nodebios dell01,dell02 apply
./nodebios dell01,dell02 jobs
~~~

`jobs` 是查看任务。`--jobs 64` 是最多同时处理 64 台机器，平时可以省略。默认并发取清单设置，未设置时为 18。

看到 `already Scheduled` 表示工具找到了已排期的 BIOS 作业，没再创建。请核对原任务编号和待生效内容。重复管理地址会被跳过并报错。某台失败时，其他机器仍会继续处理，已提交的任务不会撤销。

例如只有 dell02 失败，先单独检查它。不要重启整批机器。

~~~bash
./nodebios dell02 jobs
./nodebios dell02 pending
./nodebios dell02 apply --dry-run
~~~

### 例三：预览提示启动顺序不同怎么办？

先用 `./nodebootorder dell01` 检查当前顺序。只有你确实要调整启动顺序，并已核实预览中 Settings 的每一项时才继续。假设完整列表恰好是 Boot0002,Boot0001，命令如下。不要照搬其他服务器的编号。

~~~bash
./nodebios dell01 apply --boot-order Boot0002,Boot0001
~~~

批量提交已通过离线测试，尚未进行实机批量写入验证。

## 批量开启 PXE 和 HTTP

需要统一开启四个 PXE 和四个 HTTP 设备时使用。仅需调整已识别网卡优先级可直接预览 prefer。初始化保留接口和 BootOrder，八项指向同一板载控制器也可能是正常的中间状态。

~~~bash
./nodebios dell01,dell02 netboot-stat
./nodebios dell01,dell02 pending
./nodebios dell01,dell02 jobs
~~~

确认 BootMode=Uefi、NumberOfPxeDevices=4，排除有冲突的节点。保存完整结果，保留 Review 和错误行。

~~~bash
./nodebios dell01,dell02 netboot-init
~~~

### 逐台判断能否重启

~~~bash
./nodebios dell01 pending
./nodebios dell01 jobs
./nodetask dell01
~~~

把 JID_123456 换成刚才这台机器返回的任务编号。

~~~bash
./nodetask dell01 JID_123456
~~~

| 输出 | 处理 |
|---|---|
| No changes required | 本步骤无需重启 |
| Pending=Enabled | 开关已暂存，继续核对本次作业 |
| Scheduled 0% OK | 作业已排期。确认 JID 和全部待生效项符合本次意图后，才可安排重启 |
| Starting / JCP024 | Lifecycle Controller 忙，等待再查原任务 |
| scheduling unconfirmed | 用返回的 JID 核实状态，禁止直接重提 |
| active or conflicting iDRAC jobs | 查对应任务的名称、状态及归属，不删除其他作业 |
| conflicting pending BIOS settings 或 BootOrder | 核对 pending 和现有启动顺序，由变更负责人处理冲突，不直接 apply |
| expected deferred BIOS settings | BIOS Settings 的 ApplyTime 缺失或不是 Deferred，核实当前设置资源，暂缓写入和重启 |

例如，执行 netboot-init 时看到下面的提示，表示有人已经暂存了关闭第二个 HTTP 启动项的设置，本次请求希望开启它。

```text
dell01: conflicting pending BIOS settings: HttpDev2EnDis current=Enabled pending=Disabled target=Enabled
```

先查看原来的设置和任务，确认是谁做的变更。不要直接提交或重启。

```bash
./nodebios dell01 pending
./nodebios dell01 jobs
./nodebootorder dell01
```

`current` 是当前值，`pending` 是等待生效的值，`target` 是这次命令希望设置的值。`<unchanged>` 表示本次命令不打算修改该项，`<unverified>` 表示无法确认目标，`<none>` 表示没有该项的暂存值。已有配置完全匹配时，工具会检查能否复用已排期的任务。

只对已排期、业务已排空且获准断电的节点执行。不要把失败节点混入重启批次。netboot-init 已安排作业，无需额外 apply。

~~~bash
./nodepower dell01,dell02 cycle --backend redfish
~~~

Accepted 仅代表已受理。启动后检查本次作业 Completed 100% OK，再比对全组。确认 PxeDev1 到 4 和 HttpDev1 到 4 都是 Enabled，且无 Pending。

~~~bash
./nodetask dell01,dell02
./nodebios dell01,dell02 jobs
./nodebios dell01,dell02 netboot-stat
~~~

## 配置 PXE 前检查 BF3 端口协议


适用于单张双口 BlueField-3 的 XE9780。先执行 `./nodebios dell01 bf3-stat`。
`Mode` 是当前协议，`Pending` 是待生效协议。双口都为 Ethernet 且无待处理配置时，可直接配置 PXE。

- 从 IB 切换到以太网，执行 `./nodebios dell01 bf3-eth`。
- 从以太网切回 IB，执行 `./nodebios dell01 bf3-ib`。依赖该卡的 Ethernet PXE 将受影响。

两条设置命令逐端口处理。缺少 NetworkDeviceFunction 的端口会显示 WARNING 并计入 skipped，其他可配置端口继续处理。ready 表示协议已符合目标，pending 表示待重启生效，skipped 不代表成功。两个端口均不可配置时返回错误。变更请求在下次重启时生效，不自动重启，不支持 `--dry-run`。
如果只发现一个物理口或端口缺少网络功能，工具会等 2 秒再读取一次。仍缺口时只处理映射已核实的端口。批量操作逐台检查，只有两个端口均为目标协议且无 Pending 才算完成。
出现缺口或待生效配置时会检查活动任务。发现 Hold reboot 时暂停重启。普通重启后即使 LC 已就绪，清单仍可能更新。稍后重复查询双口和 MAC，持续缺口才考虑在维护窗口关机后执行 reseat。LinkDown 单独出现不触发恢复。
已有相同 OnReset 配置时跳过。若部分失败、存在冲突或任务异常，先核对 `bf3-stat` 和 iDRAC 作业，暂停重启。
确认两个端口配置及作业正常，排空业务后执行 `./nodepower dell01 cycle --backend redfish`。
启动完成后复查 `./nodebios dell01 bf3-stat`。切到 Ethernet 后用 `./nodemacs NODE` 确认槽位，再配置 `nodenetboot`。
旧命令 `bf3-status` 和 `bf3` 涉及 DPU/NIC 工作模式，与端口协议独立。

### 小批量切换与验收

在 XE9780 上，`./nodemacs dell01` 还会显示插槽式 BlueField 系列 IB 端口的六字节关联地址。已有 NIC 记录的物理口不会重复列出。板载 IB 和普通 ConnectX 的纯 IB 端口不会额外列出。看到 InfiniBand 地址不代表已切到以太网或可用于 PXE。
先用小范围试点。缺少 MAC 可能与清单刷新有关，单凭这一点无法判定 IB 模式。不要把尚未完成的 BIOS 初始化与端口切换合并重启。

~~~bash
./nodemacs dell01,dell02
./nodebios dell01,dell02 bf3-stat
~~~

仅对已确认需要切换的节点写入。Pending=Ethernet OnReset 表示等待重启。

~~~bash
./nodebios dell01,dell02 bf3-eth
./nodebios dell01,dell02 bf3-stat
./nodetask dell01,dell02
~~~

排除 skipped、Unknown、Hold reboot、作业异常及无需变更的机器。核对两个端口均已就绪或已正确暂存，排空业务后执行。

~~~bash
./nodepower dell01,dell02 cycle --backend redfish
~~~

启动完成后只读验收。两口都应显示 Mode=Ethernet Pending=None，并有各自有效的 MAC。LinkDown 表示当前链路未建立，实际 PXE 启动前还需确认网络连通。

~~~bash
./nodetask dell01,dell02
./nodebios dell01,dell02 bf3-stat
./nodemacs dell01,dell02
~~~

现场已观察到双口 Ethernet 和有效 MAC。反向切换到 IB 及新逻辑下的批量写入尚未实机验收。

## 普通重启后仍然缺少网口怎么办（Virtual AC Cycle）

`nodepower <节点> reseat` 要求主机与机箱均为 Off。若机箱声明支持 `Chassis.Reset` 的 `FullPowerCycle`，优先使用它，**操作后预计自动开机**。未声明该类型时，才考虑已公布的 `DellOemChassis.ExtendedReset`，请求 `ResetType=PowerCycle` 和 `FinalState=Off`。两者均不可用时停止。提交后不会自动重试或改用另一种动作。

固件公开动作时校验目标及允许值。未公布的动作不会被调用。HTTP 成功只表示请求已受理。iDRAC 断连时结果未知，恢复后先检查电源状态与生命周期日志，不自动重发。现场有 FullPowerCycle 后双口恢复的记录。另有普通 cycle 后稍晚才读到双口的记录，不能据此要求每台都做 reseat。

参考 [Dell Virtual AC Cycle](https://www.dell.com/support/kbdoc/en-ap/000175625/how-do-i-reset-and-drain-power-of-my-dell-poweredge-server) 和 [iDRAC10 1.30.xx 用户指南第 65 页](https://manuals.plus/m/83947af4ab483f0e34e9cf2c7d6dbb67c801ee50b2bfb7f6735a771113298f12_optim.pdf#page=65)。

仅在普通重启完成、等待清单刷新后仍持续缺口时考虑。先检查任务和电源，只处理单台故障机。已关机时跳过 off。off 为强制断电，须先排空业务并确认允许强制关机。

~~~bash
./nodetask dell01
./nodepower dell01 status --backend redfish
~~~

~~~bash
./nodepower dell01 off --backend redfish
~~~

~~~bash
./nodepower dell01 status --backend redfish
~~~

确认 Off 后单独执行一次。

~~~bash
./nodepower dell01 reseat
~~~

待管理通道恢复后核对电源。若返回 FinalState=Off，按维护计划另行开机。主机完成启动和硬件枚举后复查双口。

~~~bash
./nodepower dell01 status --backend redfish
./nodebios dell01 bf3-stat
./nodemacs dell01
~~~

## 设置网络启动优先级

适用于 XE9780 无 VLAN 的 IPv4 环境。槽位内某个端口缺少 MAC 时，prefer 会告警并跳过该口，只更新选中端口需要的绑定。明确指定缺少 MAC 的端口会报错，不自动改选其他端口。LinkDown 不阻止配置，但启动时需要链路可用。按实际 BIOS 属性及接口能力检查，不限定 BIOS 或 iDRAC 版本。

- 执行 `./nodebios dell01 netboot-stat` 查看 PXE 和 HTTP 各四项的开关、接口与待生效变更。
- 可选执行 `./nodebios dell01 netboot-init`，仅开启 PXE 和 HTTP 各四项，保留现有接口绑定。只提交差异并安排 BIOS 作业，不改 BootOrder，不自动重启。需要 UEFI 和四个 PXE 设备。即使只识别到两个以太网口也可初始化。此操作不会使 BF3 自动出现，目标槽位有可验证的 MAC 后再用 prefer 绑定。
- 确认作业 Scheduled 并排空业务后再重启。启动后用 `netboot-stat` 核对。也可以直接用 `nodenetboot dell01 prefer --slot 6`，已有正确绑定会跳过初始化。

管理端需安装 RACADM。先核对网卡和预览，首次配置可能替换原来的 InfiniBand 启动绑定。

### 1. 查看当前启动项和物理网口

本例目标是优先从 Slot 6 的 BlueField-3（BF3）端口 1 通过 IPv4 PXE 启动。其他机器应先核对插槽和端口，不要照搬本例的 Boot 编号。

~~~bash
./nodebootorder dell01
./nodemacs dell01
~~~

本例配置前只有 Boot0002，指向板载 InfiniBand 控制器的 PXE。网卡清单显示 Slot 6 的两个端口均为 LinkUp、400000 Mbps，Slot 1 端口 1 为 LinkUp、1000 Mbps，端口 2 为 LinkDown。两个 BF3 端口上报相同的 UEFI 路径，分别用网口 ID 和 MAC 核对。选择整张卡用 --slot 6。

### 2. 预览并设置 Slot 6 优先

~~~bash
./nodenetboot dell01 prefer --slot 6 --dry-run
~~~

确认目标后执行一次。需要改动时，工具暂存配置、回读并安排 BIOS 作业，不自动重启，也无需另跑 nodebios apply。

~~~bash
./nodenetboot dell01 prefer --slot 6
~~~

- 相同设置已暂存且没有活动作业，只补建作业。匹配的作业已 Scheduled 时，重复执行会显示原作业编号。
- 出现冲突、作业运行中或结果不明，先查 ./nodebios dell01 jobs 和 ./nodebios dell01 pending。不要并发提交、删除作业或盲目重试。
- 仅在作业已 Scheduled、业务已排空、允许断电且 BIOS Setup 没有待保存修改时，执行下一条命令。No changes required 时无需重启。

### 3. 在维护窗口通过 Redfish 断电重启

~~~bash
./nodepower dell01 cycle --backend redfish
~~~

### 4. 重启后核对启动顺序

检查对应作业是否 Completed 100% OK。等固件完成设备枚举后再查看启动项。如果首次查询没有输出，先检查作业状态，稍后重新查询启动顺序，不要直接重复提交配置。

~~~bash
./nodebios dell01 jobs
./nodebootorder dell01
./nodenetboot dell01 prefer --slot 6 --dry-run
~~~

### 5. 判断是否需要再次排序

本例重启后实际出现以下 8 个 IPv4 启动项。第一项 Boot0002 保留了编号，但已从板载 InfiniBand 切换到 Slot 6 端口 1。验收时要核对协议、插槽、端口及对应 MAC。

| 顺序 | UEFI 编号 | 启动设备 | 物理网口 |
|---:|---|---|---|
| 1 | Boot0002 | PXE Device 1 | NIC.Slot.6-1-1 |
| 2 | Boot0000 | HTTP Device 1 | NIC.Slot.6-1-1 |
| 3 | Boot0001 | HTTP Device 2 | NIC.Slot.6-2-1 |
| 4 | Boot0003 | HTTP Device 3 | NIC.Slot.1-1-1 |
| 5 | Boot0004 | HTTP Device 4 | NIC.Slot.1-2-1 |
| 6 | Boot0005 | PXE Device 2 | NIC.Slot.6-2-1 |
| 7 | Boot0006 | PXE Device 3 | NIC.Slot.1-1-1 |
| 8 | Boot0007 | PXE Device 4 | NIC.Slot.1-2-1 |

- **只要求 BF3 端口 1 的 PXE 排第一**，本例已满足，无需再改。
- **要求 BF3 两个端口的 PXE 分列第一、第二**，本例端口 2 仍在第六位。核对第 4 步预览的前两项是否为 Boot0002、Boot0005。确认后再执行第 2 步的写入命令，按新作业状态安排重启和复查。

本例确认了启动项生成和首选设备。实际从网络加载镜像及系统启动结果未验证。

如果输出显示 no job created，先核对 pending 和启动顺序，再按本手册的 apply 步骤处理。若已经返回已排期的任务编号，不再提交。

若 Port 1 的 MAC 为 null，日志可能显示 missing MAC, skipped。此时首项可能是 Port 2，即使作业成功也没有满足 Port 1 优先的要求。待 Port 1 恢复后重新预览，再决定是否提交。

### 两台机器都要从同一插槽启动

先核对两台机器的插槽和 MAC。示例中两台的目标网卡都在 Slot 6。如果插槽不同，分开操作。

~~~bash
./nodemacs dell01,dell02
./nodenetboot dell01,dell02 prefer --slot 6 --dry-run
~~~

逐台确认预览符合预期，没有缺失目标口、陌生配置或进行中的任务，再提交。两台机器各自保存配置，命令不会重启主机。

~~~bash
./nodenetboot dell01,dell02 prefer --slot 6 --jobs 2
./nodebios dell01,dell02 jobs
~~~

- 看到 preflight failed 表示整批预检没通过，本次没有写入。先解决报错的机器或缩小范围。
- 进入写入阶段后，某台失败不会撤销其他机器的任务。先查出错机器的 pending 和 jobs，不要整批重试。
- 创建作业后工具会短时等待排期，等待受单节点时限约束。若显示 JCP024 或 scheduling unconfirmed，保留原任务编号，用自己的编号替换下面的示例，先查询，不要再次提交。

~~~bash
./nodetask dell02 JID_123456
~~~

只有确认作业排期和待生效内容正确的机器才安排维护重启。完成后再查每台的实际启动顺序。此批量流程已做离线测试，尚未实机批量验收。

## 临时进入 BIOS 和持续网络启动

- 仅下次进入 BIOS，执行 ./nodeboot dell01 bios --backend redfish。
- 仅下次使用 PXE，执行 ./nodeboot dell01 pxe --backend redfish。
- 持续使用 PXE，执行 ./nodeboot dell01 pxe --persistent --backend redfish。
- 取消覆盖，执行 ./nodeboot dell01 clear --backend redfish。

按设备实际支持的模式设置。命令不重启，不修改 BootOrder。回读失败时先核实当前覆盖状态。持续 PXE 不指定网卡，需要指定网卡时使用 nodenetboot prefer。

### 单次进入 Setup

~~~bash
./nodeboot dell01 bios --backend redfish
~~~

确认返回一次性 BiosSetup 已受理后，优先按正常维护流程重启。以下 reset 是强制重启，仅在已排空业务并允许强制重启时使用。设置失败时先停止。

~~~bash
./nodepower dell01 reset --backend redfish
~~~

## 怎样确认真的从网络启动了

1. 用 `./nodemacs dell01` 记下目标口的 MAC。例如目标是 Slot 6 端口 1，就找 `NIC.Slot.6-1-1`。确认地址有效、链路为 LinkUp。
2. 用 `./nodebootorder dell01` 核对首项的 PXE、插槽、端口和 MAC。若已经是目标口，不必再改。需要固定指定网口时看[启动顺序](#设置网络启动优先级)。
3. 在装机服务中核对该 MAC 对应的节点、镜像和目标磁盘。打开 iDRAC 虚拟控制台，观察计划中的下一次启动。不要为了检查顺序反复重启。
4. 看到网口获得地址、下载启动文件并进入预期安装程序，再核对服务端同一个 MAC 的请求记录。只有 BootOrder 截图还不能确认装机成功。
5. 装完后按现场流程撤销自动装机任务。若设置过持续 PXE，执行 `./nodeboot dell01 clear --backend redfish` 取消覆盖。它不会还原被修改过的持久启动顺序。需要下一次从本地盘启动时，可在设备支持的情况下执行 `./nodeboot dell01 disk --backend redfish`，再核对实际启动的系统。

## 关机重启还是重置管理卡

先用 `./nodepower dell01 status --backend redfish` 查看电源。下表每行是不同选择，切勿依次执行。涉及主机停机时先停止业务并确认维护窗口。

| 想做什么 | 选择一条命令 | 预期结果 |
|---|---|---|
| 给已关机的机器开机 | `./nodepower dell01 on --backend redfish` | 电源变为 On，操作系统仍需启动时间 |
| 请操作系统正常关机 | `./nodepower dell01 shutdown --backend redfish` | 等到 Off。若长时间仍为 On，先查操作系统 |
| 强制关机 | `./nodepower dell01 off --backend redfish` | 立即断电，未保存的数据可能丢失 |
| 强制重启主机 | `./nodepower dell01 reset --backend redfish` | 重新启动，不要求完整断电 |
| 让已排期的设置生效 | `./nodepower dell01 cycle --backend redfish` | 断电后再上电，需回查任务和实际设置 |
| 普通重启后仍缺少网口 | `./nodepower dell01 reseat` | 仅在主机和机箱均关机后考虑，先读[恢复步骤](#普通重启后仍然缺少网口怎么办virtual-ac-cycle) |
| 仅重启 iDRAC | `./nodebmc dell01 reset` | 管理连接会中断，不向主机发重启命令 |

如果 iDRAC 响应异常，先排除管理网络故障，确认没有固件升级、配置任务或远程安装正在进行。重启 iDRAC 后等管理连接恢复，再执行 `./nodebmc dell01 info`。超时期间不要反复发出重置请求。

## 用虚拟光驱安装系统

适合没有 PXE 环境的单机。请准备可启动的 ISO，放到 iDRAC 能访问的 HTTP 服务器。把示例地址换成实际地址。先确认虚拟介质许可和槽位。已有他人镜像时停止。

~~~bash
./nodevm dell01 lic
./nodevm dell01 status
~~~

挂载并查看镜像名。若失败，先检查 iDRAC 到文件服务器的网络和访问日志，参见[介质排障](../docs/VIRTUAL-MEDIA-NETWORK.md)。

~~~bash
./nodevm dell01 mount http://192.0.2.20/os/install.iso
./nodevm dell01 status
~~~

仅在镜像挂载成功且设备支持虚拟光驱启动时设置一次性引导。

~~~bash
./nodeboot dell01 cdrom
~~~

确认已受理后，在维护窗口开机或重启，使用 iDRAC 虚拟控制台确认进入安装界面。核对目标磁盘后再继续。当安装程序明确不再需要介质时，先确认仍是自己的镜像，再卸载并核对槽位。

~~~bash
./nodevm dell01 umount
./nodevm dell01 status
~~~

现场仅验证过非启动 HTTP 测试镜像的挂载、回读和卸载。可启动镜像引导和完整安装尚未实机验收。

## 一批机器如何只处理失败节点

下面假设有三台服务器。先检查它们的固件和网络启动设置。结果中每行开头都有节点名，按组件名核对版本，避免把不同组件的版本混在一起。

~~~bash
./nodefw dell01,dell02,dell03 show
./nodebios dell01,dell02,dell03 netboot-stat --jobs 64
~~~

节点很多时，可以给这组名字取个临时名称 NODELIST。只在当前终端有效。以下两行一起用，第一行等号两边不加空格。tee 会把屏幕输出保存到当前目录，已有同名文件会被覆盖。

~~~bash
NODELIST=dell01,dell02,dell03
./nodebios "$NODELIST" netboot-stat --jobs 64 2>&1 | tee netboot-check.log
~~~

先看原始日志。第一条找出需要人工核对的行，第二条把相同结果归在一起。没有安装 dshbak 时跳过第二条即可。没有报错行时也要核对每台都有输出。

~~~bash
grep -Ei 'ERROR|WARNING|Pending=|unconfirmed|failed|timeout' netboot-check.log
dshbak -c < netboot-check.log
~~~

假设只有 dell02 报错，先单独查它。

~~~bash
./nodebios dell02 pending
./nodebios dell02 jobs
./nodetask dell02
~~~

- 已经成功的机器不再写入。已有任务编号时先查原任务。
- 只有确认没有冲突、未排期且仍需初始化时，才单独执行 `./nodebios dell02 netboot-init`。
- 仅重启已排期、已核对变更且允许停机的机器。重启后重新执行最上面的全组查询，核对开关和 Pending。不同机器的 MAC 和任务编号本来就会不同。

## 故障速查

先保留节点名、报错时间和完整任务编号。用 `./nodeeventlog dell01` 查系统事件日志（SEL），用 `./nodetask dell01` 查管理任务。需要追查配置和启动过程时，在 iDRAC 网页打开 Lifecycle Log，按时间与任务编号对照。排查前不要清空日志。

| 看到的现象 | 先做什么 |
|---|---|
| Redfish 正常，IPMI 提示 RMCP+ 失败 | 检查 UDP 623、账号权限和 IPMI 开关，见[单机排查](#新机-ipmi-初始化与验收) |
| Scheduled 0%、JCP024 或 pending 冲突 | 对照[作业状态表](#逐台判断能否重启)，不要重复提交 |
| BF3 只有一个口、MAC 为 null 或 UEFI0416 | 等硬件清单刷新，再查 bf3-stat 和 nodemacs。持续缺口才考虑恢复 |
| PXE 指向板载 IB | 查 Slot 6 的 MAC，再预览 `./nodenetboot dell01 prefer --slot 6 --dry-run` |
| 重启后启动项为空 | 看控制台是否仍在开机自检（POST），检查任务和硬件枚举，完成后再读启动顺序 |
| PXE 口正确但获取不到地址 | 核对链路、交换机端口、VLAN 和 DHCP 服务端是否收到该 MAC 的请求 |
| 已有 IP 但未加载安装程序 | 核对启动文件路径、架构、文件服务日志与镜像权限 |
| 串口没有输出或会话占用 | 先查 IPMI 和 SOL 开关，再查 BIOS 串口重定向和操作系统串口配置。用 Ctrl-] 退出自己的会话，不强制踢出他人 |
| iDRAC 不响应 | 先确认管理网络和其他节点是否正常，再按[电源操作](#关机重启还是重置管理卡)区分主机和管理卡 |

[返回用户手册目录](README.md) · [查看 XE9780 历史验收范围](../docs/DELL-XE9780.md)

### 撤销尚未执行的 iDRAC 作业

假设节点叫 dell01。先查任务列表，找到你想撤销的作业编号。

    ./nodetask dell01

把下面的 JID_123456 换成列表中的实际编号，先核对任务名称和状态，再预览。

    ./nodetask dell01 JID_123456
    ./nodetask dell01 JID_123456 cancel --dry-run

撤销 BIOS 作业可能清除该作业的待生效设置。确认不再需要它后再执行。

    ./nodetask dell01 JID_123456 cancel
    ./nodetask dell01
    ./nodebios dell01 pending

只处理指定的待执行作业。正在运行的作业不能强制删除。若结果未确认，先重新查询，避免重复提交。不同节点的作业编号通常不同，请逐台核对。

### iDRAC 作业卡住，如何清空队列

只有确认全部作业都可以放弃时才使用本操作。它可能中断正在执行的作业、丢弃待生效设置并清除历史记录。若只需撤销一条待执行作业，请用上面的 `cancel`。进度为 20% 本身不能证明作业卡住。

先在管理机安装 RACADM，把示例中的 `dell01` 换成一台实际节点。核对作业和待生效设置。

```bash
./nodetask dell01 --clear-all --dry-run
./nodebios dell01 pending
```

确认节点已排空，且队列里没有需要保留的 BIOS、网卡或固件升级任务后，执行一次。

```bash
./nodetask dell01 --clear-all --force
```

命令不会重启服务器。收到受理提示后等待 120 秒，再运行下面两条命令。遇到超时也先查询，避免重复清理。

```bash
./nodetask dell01 --clear-all --dry-run
./nodebios dell01 pending
```

看到空队列、确认待生效设置符合预期后再提交新作业。

### 从已挂载的 ISO 启动一次

把 dell01 换成实际节点名。先确认虚拟光驱显示 inserted=True 且镜像名正确。

```bash
./nodevm dell01
./nodeboot dell01 cdrom
```

看到 `One-time virtual CD verified via iDRAC (VCD-DVD)` 表示已核对一次性虚拟光驱设置，永久启动顺序不变。命令不会重启。若提示已有启动覆盖，请先核对原设置。重启后用 iDRAC 控制台确认进入 ISO 启动界面。

确认节点已排空且允许停机后，单独重启。

```bash
./nodepower dell01 cycle --backend redfish
```

通过 iDRAC 虚拟控制台确认进入 ISO 启动菜单。光驱标志本身无法证明已经从指定镜像启动。
