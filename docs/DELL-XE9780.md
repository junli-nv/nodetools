# Dell PowerEdge XE9780 快速用户手册

从仓库根目录用 Bash 操作。先在 inventory.ini 核对管理地址、Dell HGX 分组和凭据。建议先走通一台，再按相同配置分批。每段按需执行，切勿整页粘贴。

| 目标 | 操作 | 完成标志 |
|---|---|---|
| 管理通道 | [单机核查](#新机-ipmi-初始化与验收) → [批量配置](#批量配置-idrac-和-ipmi) | 显式通过 IPMI 读到 On 或 Off |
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

单机用小写 node，批量用大写 NODELIST。清单名用英文逗号连接且不带空格。示例并发 64，先核对展开的目标。dshbak 仅用于归并相同输出，未安装时去掉对应管道。

~~~bash
set -o pipefail
read -r -p '查询范围，例如 dell01,dell02 ' NODELIST
./nodelist --long
./nodepower "${NODELIST:?}" status --backend redfish --jobs 64
~~~

## 新机 IPMI 初始化与验收

先选择一台新机。管理端到 iDRAC 的 UDP 623 请求和回程应可通行。

### 1. 先判断是否需要修改

~~~bash
read -r -p '输入清单内的单台节点名 ' node
./nodebmc "$node" account list
./nodebmc "$node" ipmi
./nodepower "$node" status --backend redfish
./nodepower "$node" status --backend ipmi
~~~

IPMI 返回 On 或 Off 即通过电源状态查询。此时无需重设密码或重写开关，按需转到第 5 步验证 SOL。Redfish 成功只说明 HTTPS 管理可用。若 Redfish 也失败，先核对节点名、地址、路由和凭据。不要把 NODE 当实际节点名。

### 2. 核对账号与全局开关

已有 root 需为 Enabled。确需管理员权限并获授权后才执行第一条写入，它会同时设置角色、IPMI LAN 权限及账号 SOL。按用户名定位，避免把空槽 9 当成 root。第二条用于开启全局 IPMI LAN 和 SOL，保留原有通道权限上限。

~~~bash
./nodebmc "$node" account role root Administrator
./nodebmc "$node" ipmi --set enable
./nodebmc "$node" account list
./nodebmc "$node" ipmi
~~~

最后两条是回读。若启用命令末尾的电源查询失败，仍需回读开关，再查第 4 步。不要循环写入。

### 3. 仅在确需初始化本地密码时操作

若设备曾通过哈希配置导入账号，参见 [Dell KB 000178105](https://www.dell.com/support/kbdoc/en-us/000178105/idrac-ipmi-over-lan-connections-fail-after-importing-server-configuration-profile)。未收到通道能力应答时先排查网络。以下命令会修改 iDRAC 本地账号，即使输入相同密码也提交一次。预先确认备用管理通道。关闭命令跟踪，密码不会写进示例或命令历史，但执行期间仍可能出现在进程参数中。

~~~bash
set +x
read -rs -p '输入目标密码 ' pw
echo
./nodebmc "$node" account password root "$pw" --timeout 45 --node-timeout 75
unset pw
~~~

命令先验证新 Redfish 登录，再用同一凭据查询 IPMI。若提示 Redfish 已验证、IPMI 失败，不要重复改密。写入超时表示结果未知，先查 iDRAC 日志和登录状态。同值密码登录成功不能单独证明写入。工具不会修改清单，仅在实际凭据变化时同步。45/75 秒是本次成功提交所用的显式时限。Dell 密码 PATCH 的默认请求时限现为 20 秒，仍受节点预算约束，尚未用该默认值实机写入。

### 4. RMCP+ 会话失败时定位

在管理端另开终端，输入本机清单中的 BMC IPv4 地址，仅抓包头摘要。随后在原终端执行一次第 5 步的 IPMI 状态查询。

~~~bash
read -r -p 'BMC IPv4 ' bmc
ip route get "$bmc"
timeout 15 tcpdump -nn -q -i any "udp and host $bmc and port 623"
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
./nodepower "$node" status --backend ipmi
~~~

仅在状态查询通过并确认没有占用其他控制台时，执行下列交互命令。确认收到目标主机串口输出，按 Ctrl-] 退出，核实会话已释放。不要强制关闭他人会话。

~~~bash
./nodeconsole "$node" open
~~~

**现场记录（2026-12-21，iDRAC 1.30.65.51）** 单台新机 Redfish 可登录，IPMI LAN 与 SOL 已开启，用户和通道权限均为管理员。原生 ipmitool 在 Get Channel Authentication Capabilities 阶段发出两次请求，无 UDP 623 应答。RACADM 同值重写两项成功并回读，复测仍失败。未定位到具体丢包点。该机 IPMI 未通过，SOL 未验收。下文历史样本不代表本次结果。

参考 [Dell iDRAC10 用户指南](https://www.dell.com/support/manuals/en-us/idrac10-lifecycle-controller-v3-xx-series/idrac10_1.30.xx_ug/Revision-history?guid=guid-9c3f29cc-789c-43e1-9423-c6d874934fa3&lang=en-us) 和 [1.30.65.51 发布说明](https://www.dell.com/support/manuals/en-us/idrac10-lifecycle-controller-v3-xx-series/idrac10_pub_rn_maj_1.30.65.51/iDRAC10-1306551-Release-Notes?guid=guid-d517bb2f-5a63-43b6-9912-c52ac57b0d47&lang=en-us)。

## 批量配置 iDRAC 和 IPMI

先查账号、开关和 IPMI 实际可用性。只对需要同一变更的节点执行相应写入。若各项范围不同，每段重新输入目标。已通过验收的节点跳过。

~~~bash
./nodebmc "${NODELIST:?}" account list --jobs 64
./nodebmc "$NODELIST" ipmi --jobs 64
./nodepower "$NODELIST" status --backend ipmi --jobs 64 | dshbak -c
~~~

~~~bash
read -r -p '需开启 IPMI 的节点 ' targets
./nodebmc "${targets:?}" ipmi --set enable --jobs 64
~~~

~~~bash
read -r -p '已批准提升 root 权限的节点 ' targets
./nodebmc "${targets:?}" account role root Administrator --jobs 64
~~~

仅在确需重设同一 iDRAC 本地账号密码时执行，先确认备用管理通道。输入会进入进程参数，不要使用 -x。若目标密码与清单一致，无需改清单。Redfish 验证成功但 IPMI 失败时按单机第 4 步排查。

~~~bash
set +x
read -r -p '需设置同一密码的节点 ' targets
read -rs -p '新密码 ' pw
echo
if [[ -n $targets && -n $pw ]]; then
    ./nodebmc "$targets" account password root "$pw" --jobs 64
fi
unset pw
~~~

回读全组。不要通过重启服务器来验证 IPMI。

~~~bash
./nodebmc "${NODELIST:?}" account list --jobs 64
./nodebmc "$NODELIST" ipmi --jobs 64
./nodepower "$NODELIST" status --backend ipmi --jobs 64 | dshbak -c
~~~

## 批量开启 PXE 和 HTTP

需要统一开启四个 PXE 和四个 HTTP 设备时使用。仅需调整已识别网卡优先级可直接预览 prefer。初始化保留接口和 BootOrder，八项指向同一板载控制器也可能是正常的中间状态。

~~~bash
./nodebios "${NODELIST:?}" netboot-stat --jobs 64 | dshbak -c
./nodebios "$NODELIST" pending --jobs 64
./nodebios "$NODELIST" jobs --jobs 64
~~~

确认 BootMode=Uefi、NumberOfPxeDevices=4，排除有冲突的节点。保存完整结果，保留 Review 和错误行。

~~~bash
read -r -p '需要初始化的节点 ' targets
log=$(mktemp) && echo "$log" && ./nodebios "${targets:?}" netboot-init --jobs 64 2>&1 | tee "$log"
~~~

### 逐台判断能否重启

~~~bash
read -r -p '要检查的单台节点 ' node
./nodebios "${node:?}" pending
./nodebios "$node" jobs
./nodetask "$node"
~~~

如有 JID，用同一节点返回的编号查看详情。

~~~bash
read -r -p '完整 JID ' jid
./nodetask "${node:?}" "${jid:?}"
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

只对已排期、业务已排空且获准断电的节点执行。不要把失败节点混入重启批次。netboot-init 已安排作业，无需额外 apply。

~~~bash
read -r -p '已逐台确认可重启的节点 ' reboot_nodes
./nodepower "${reboot_nodes:?}" cycle --backend redfish
~~~

Accepted 仅代表已受理。启动后检查本次作业 Completed 100% OK，再比对全组。确认 PxeDev1 到 4 和 HttpDev1 到 4 都是 Enabled，且无 Pending。

~~~bash
./nodetask "${reboot_nodes:?}"
./nodebios "$reboot_nodes" jobs
./nodebios "${NODELIST:?}" netboot-stat --jobs 64 | dshbak -c
~~~

## 配置 PXE 前检查 BF3 端口协议


适用于单张双口 BlueField-3 的 XE9780。先执行 `./nodebios NODE bf3-stat`。
`Mode` 是当前协议，`Pending` 是待生效协议。双口都为 Ethernet 且无待处理配置时，可直接配置 PXE。

- 从 IB 切换到以太网，执行 `./nodebios NODE bf3-eth`。
- 从以太网切回 IB，执行 `./nodebios NODE bf3-ib`。依赖该卡的 Ethernet PXE 将受影响。

两条设置命令逐端口处理。缺少 NetworkDeviceFunction 的端口会显示 WARNING 并计入 skipped，其他可配置端口继续处理。ready 表示协议已符合目标，pending 表示待重启生效，skipped 不代表成功。两个端口均不可配置时返回错误。变更请求在下次重启时生效，不自动重启，不支持 `--dry-run`。
如果只发现一个物理口或端口缺少网络功能，工具会等 2 秒再读取一次。仍缺口时只处理映射已核实的端口。批量操作逐台检查，只有两个端口均为目标协议且无 Pending 才算完成。
出现缺口或待生效配置时会检查活动任务。发现 Hold reboot 时暂停重启。普通重启后即使 LC 已就绪，清单仍可能更新。稍后重复查询双口和 MAC，持续缺口才考虑在维护窗口关机后执行 reseat。LinkDown 单独出现不触发恢复。
已有相同 OnReset 配置时跳过。若部分失败、存在冲突或任务异常，先核对 `bf3-stat` 和 iDRAC 作业，暂停重启。
确认两个端口配置及作业正常，排空业务后执行 `./nodepower NODE cycle --backend redfish`。
启动完成后复查 `./nodebios NODE bf3-stat`。切到 Ethernet 后用 `./nodemacs NODE` 确认槽位，再配置 `nodenetboot`。
旧命令 `bf3-status` 和 `bf3` 涉及 DPU/NIC 工作模式，与端口协议独立。

### 小批量切换与验收

先用小范围试点。缺少 MAC 可能与清单刷新有关，单凭这一点无法判定 IB 模式。不要把尚未完成的 BIOS 初始化与端口切换合并重启。

~~~bash
read -r -p 'BF3 试点节点 ' pilot
./nodemacs "${pilot:?}"
./nodebios "$pilot" bf3-stat
~~~

仅对已确认需要切换的节点写入。Pending=Ethernet OnReset 表示等待重启。

~~~bash
read -r -p '需切换 Ethernet 的节点 ' targets
./nodebios "${targets:?}" bf3-eth
./nodebios "$targets" bf3-stat
./nodetask "$targets"
~~~

排除 skipped、Unknown、Hold reboot、作业异常及无需变更的机器。核对两个端口均已就绪或已正确暂存，排空业务后执行。

~~~bash
read -r -p '已核对并获准重启的 BF3 节点 ' bf3_reboot
./nodepower "${bf3_reboot:?}" cycle --backend redfish
~~~

启动完成后只读验收。两口都应显示 Mode=Ethernet Pending=None，并有各自有效的 MAC。LinkDown 表示当前链路未建立，实际 PXE 启动前还需确认网络连通。

~~~bash
./nodetask "${pilot:?}"
./nodebios "$pilot" bf3-stat
./nodemacs "$pilot"
~~~

现场已观察到双口 Ethernet 和有效 MAC。反向切换到 IB 及新逻辑下的批量写入尚未实机验收。

## Virtual AC Cycle

`nodepower <节点> reseat` 要求主机与机箱均为 Off。若机箱声明支持 `Chassis.Reset` 的 `FullPowerCycle`，优先使用它，**操作后预计自动开机**。未声明该类型时，才考虑已公布的 `DellOemChassis.ExtendedReset`，请求 `ResetType=PowerCycle` 和 `FinalState=Off`。两者均不可用时停止。提交后不会自动重试或改用另一种动作。

固件公开动作时校验目标及允许值。未公布的动作不会被调用。HTTP 成功只表示请求已受理。iDRAC 断连时结果未知，恢复后先检查电源状态与生命周期日志，不自动重发。现场有 FullPowerCycle 后双口恢复的记录。另有普通 cycle 后稍晚才读到双口的记录，不能据此要求每台都做 reseat。

参考 [Dell Virtual AC Cycle](https://www.dell.com/support/kbdoc/en-ap/000175625/how-do-i-reset-and-drain-power-of-my-dell-poweredge-server) 和 [iDRAC10 1.30.xx 用户指南第 65 页](https://manuals.plus/m/83947af4ab483f0e34e9cf2c7d6dbb67c801ee50b2bfb7f6735a771113298f12_optim.pdf#page=65)。

仅在普通重启完成、等待清单刷新后仍持续缺口时考虑。先检查任务和电源，只处理单台故障机。已关机时跳过 off。off 为强制断电，须先排空业务并确认允许强制关机。

~~~bash
read -r -p '持续缺口的单台故障节点 ' node
./nodetask "${node:?}"
./nodepower "$node" status --backend redfish
~~~

~~~bash
./nodepower "${node:?}" off --backend redfish
~~~

~~~bash
./nodepower "${node:?}" status --backend redfish
~~~

确认 Off 后单独执行一次。

~~~bash
./nodepower "${node:?}" reseat
~~~

待管理通道恢复后核对电源。若返回 FinalState=Off，按维护计划另行开机。主机完成启动和硬件枚举后复查双口。

~~~bash
./nodepower "${node:?}" status --backend redfish
./nodebios "$node" bf3-stat
./nodemacs "$node"
~~~

## 设置网络启动优先级

适用于 XE9780 无 VLAN 的 IPv4 环境。槽位内某个端口缺少 MAC 时，prefer 会告警并跳过该口，只更新选中端口需要的绑定。明确指定缺少 MAC 的端口会报错，不自动改选其他端口。LinkDown 不阻止配置，但启动时需要链路可用。按实际 BIOS 属性及接口能力检查，不限定 BIOS 或 iDRAC 版本。

- 执行 `./nodebios NODE netboot-stat` 查看 PXE 和 HTTP 各四项的开关、接口与待生效变更。
- 可选执行 `./nodebios NODE netboot-init`，仅开启 PXE 和 HTTP 各四项，保留现有接口绑定。只提交差异并安排 BIOS 作业，不改 BootOrder，不自动重启。需要 UEFI 和四个 PXE 设备。即使只识别到两个以太网口也可初始化。此操作不会使 BF3 自动出现，目标槽位有可验证的 MAC 后再用 prefer 绑定。
- 确认作业 Scheduled 并排空业务后再重启。启动后用 `netboot-stat` 核对。也可以直接用 `nodenetboot NODE prefer --slot 6`，已有正确绑定会跳过初始化。

管理端需安装 RACADM。先核对网卡和预览，首次配置可能替换原来的 InfiniBand 启动绑定。

### 1. 查看当前启动项和物理网口

本例目标是优先从 Slot 6 的 BlueField-3（BF3）端口 1 通过 IPv4 PXE 启动。其他机器应先核对插槽和端口，不要照搬本例的 Boot 编号。

~~~bash
read -r -p '要设置启动顺序的单台节点 ' node
./nodebootorder "$node"
./nodemacs "$node"
~~~

本例配置前只有 Boot0002，指向板载 InfiniBand 控制器的 PXE。网卡清单显示 Slot 6 的两个端口均为 LinkUp、400000 Mbps，Slot 1 端口 1 为 LinkUp、1000 Mbps，端口 2 为 LinkDown。两个 BF3 端口上报相同的 UEFI 路径，分别用网口 ID 和 MAC 核对。选择整张卡用 --slot 6。

### 2. 预览并设置 Slot 6 优先

~~~bash
./nodenetboot "$node" prefer --slot 6 --dry-run
~~~

确认目标后执行一次。需要改动时，工具暂存配置、回读并安排 BIOS 作业，不自动重启，也无需另跑 nodebios apply。

~~~bash
./nodenetboot "$node" prefer --slot 6
~~~

- 相同设置已暂存且没有活动作业，只补建作业。匹配的作业已 Scheduled 时，重复执行会显示原作业编号。
- 出现冲突、作业运行中或结果不明，先查 ./nodebios "$node" jobs 和 ./nodebios "$node" pending。不要并发提交、删除作业或盲目重试。
- 仅在作业已 Scheduled、业务已排空、允许断电且 BIOS Setup 没有待保存修改时，执行下一条命令。No changes required 时无需重启。

### 3. 在维护窗口通过 Redfish 断电重启

~~~bash
./nodepower "$node" cycle --backend redfish
~~~

### 4. 重启后核对启动顺序

检查对应作业是否 Completed 100% OK。等固件完成设备枚举后再查看启动项。如果首次查询没有输出，先检查作业状态，稍后重新查询启动顺序，不要直接重复提交配置。

~~~bash
./nodebios "$node" jobs
./nodebootorder "$node"
./nodenetboot "$node" prefer --slot 6 --dry-run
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

旧固件 BIOS 1.9.16 沿用手动 apply 流程。下文为历史记录。

若 Port 1 的 MAC 为 null，日志可能显示 missing MAC, skipped。此时首项可能是 Port 2，即使作业成功也没有满足 Port 1 优先的要求。待 Port 1 恢复后重新预览，再决定是否提交。

## 临时进入 BIOS 和持续网络启动

- 仅下次进入 BIOS，执行 ./nodeboot NODE bios --backend redfish。
- 仅下次使用 PXE，执行 ./nodeboot NODE pxe --backend redfish。
- 持续使用 PXE，执行 ./nodeboot NODE pxe --persistent --backend redfish。
- 取消覆盖，执行 ./nodeboot NODE clear --backend redfish。

按设备实际支持的模式设置。命令不重启，不修改 BootOrder。回读失败时先核实当前覆盖状态。持续 PXE 不指定网卡，需要指定网卡时使用 nodenetboot prefer。

### 单次进入 Setup

~~~bash
read -r -p '临时进入 BIOS 的单台节点 ' node
./nodeboot "${node:?}" bios --backend redfish
~~~

确认返回一次性 BiosSetup 已受理后，优先按正常维护流程重启。以下 reset 是强制重启，仅在已排空业务并允许强制重启时使用。设置失败时先停止。

~~~bash
./nodepower "${node:?}" reset --backend redfish
~~~

## 旧脚本对照与历史验收

样本为 B300、Xeon 6767P、iDRAC 1.30.60.52、BIOS 1.9.16。表中命令省略主机名。读数、预览和写入分别验收。

| 旧脚本 | 入口 | 本轮核对结果与边界 |
|---|---|---|
| ins-racadm.sh | `nodetools_runtime/oem/vendors/dell/hgx/ins-racadm.sh --check` | 管理端 11.4.0.0 预检通过。Ubuntu 24.04 amd64 可用 `--install [ARCHIVE]`，新装未实测 |
| nodebf3.dell | `nodebios NODE bf3-status` | 实测两个端口配置为 NIC。旧脚本的模式写入、建任务和开机未执行。其他平台的 `bf3` 可能写 BIOS |
| nodebios.dell | `nodebios`、`pending`、`base --dry-run`、`opt --dry-run` | 查询和预览实测。base 只关 SNC 和 CPU 虚拟化，opt 增加 PerfOptimized。base 已实机暂存 SNC 并验证激活和 OS 拓扑，opt 仅预览 |
| nodebootorder.dell | `nodebootorder` | 实机和标准样本均为 3 个启动项 |
| nodeeventlog.dell | `nodeeventlog` | 实机读取 SEL，清空未验证 |
| nodefan.dell | `nodefan`、`check`、`max`、`auto` | 两台验证 Max 和 Off，仅调偏移，保留排风上限和 ThermalProfile |
| nodefru.dell | `nodefru` | 标准样本已脱敏并回放 |
| nodeinventory.dell | `nodeinventory`、`nodefw NODE show` | DellSoftwareInventory 的 54 条 Installed 与 RACADM 当前固件按 FQDD 和版本逐项一致，38 条可用和 6 条回滚版本也逐项一致 |
| nodeipmi.dell | `nodebmc NODE ipmi` | 之前在一台启用并验证，保留原权限，不强制 PrivLimit 4 |
| nodemacs.dell | `nodemacs` | 回放 4 个以太网地址 |
| nodemon.dell | `nodemon`、`--psu-policy`、`trace`、`history`、`average` | 保留 GPU_W。trace 实测每台 127 条。history 返回温度统计，不自动导出 CSV。average 依赖 OME-PMP，现场样本未发现报告 |
| nodenetboot.dell | `nodenetboot` | 旧 mac 动作的 Id、MACAddress 和 UefiDevicePath 由 nodemacs 提供。只读列表有回放，prefer 支持单机 IPv4 暂存、预览与回读。已删除旧固定槽位 net 分支及关联电源动作 |
| nodepsu.dell | `nodepsu`、`--details`、`policy [MODE]` | `policy` 查询，`policy --help` 列出本机策略。`nm` 为模块冗余，`failover` 为 A/B 电网冗余，`max` 关闭冗余。指定模式即单机写入，预览加 `--dry-run` |
| nodetemp.dell | `nodetemp`、`nodeinlet` | 进出风和 CPU 温度有回放 |
| nodeuser.dell | `nodeos NODE bmc listuser` | 账号管理走 OS 入口。没有自动把固定槽位 9 提升为管理员 |
| nodevm.dell | `nodevm`、`lic`、`enable`、`mount`、`umount` | 许可只读查询、HTTP 非启动 ISO 挂载、镜像名回读、卸载和双槽恢复均通过。未修改许可或使能状态 |

## 注意事项

安装包来自 [Dell 2FGYM](https://www.dell.com/support/home/en-us/drivers/driversdetails?driverid=2fgym)。检查通过时跳过安装。在线安装依赖 curl，离线安装使用同版本原包。两者均校验 SHA-256。现场 racadm 返回证书告警，应核实管理网络的信任配置。

`nodebios NODE bf3-status` 显示配置值。Disabled 对应 NIC，Enabled 对应 DPU。实际生效需另核实，参见 [NVIDIA BlueField 文档](https://docs.nvidia.com/networking/display/nvidia-bluefield-bsp-v4-13-2-2025-lts-u2.pdf#page=227)。

PSU_MODE 来自 ServerPwr.1.PSRedPolicy，PSU_HEALTH 和 PSU_STATE 来自 PowerSupplyRedundancy。10 节点带策略查询用时 7.14 秒。已知机型时汇总 4 次 GET，开启选项后 6 次。其他厂商尚无同等策略认证。

2026-12-15，单台 XE9780，iDRAC 1.30.60.52，12 个 3200 W PSU，固件 1B16。
旧版 mode、rs 改为 policy。旧版顶层模式和 --apply 已移除，旧预览脚本迁移时须显式加 --dry-run。
三种预览均未改变原策略。首次 nm 遇到 HTTP 412，回读确认原策略不变，核查 ETag 后重新执行成功，未关闭条件写入。
用 `nodepsu NODE policy MODE` 逐次切换 failover → nm → max → failover，每阶段 12 个模块均为 OK。
nm 回读 OK/Enabled。max 策略为 Not Redundant，运行状态由 Enabled 变为 Disabled。
恢复 A/B Grid Redundant 后首次回读 OK/Disabled，随后 `nodepsu NODE policy` 和 `nodemon NODE --psu-policy` 均确认 OK/Enabled。
主机仍为 On，Slurm BootTime 未变。confirmed 表示策略已回读，运行状态可能滞后。未测试断电或带载故障转移。

标准快照包含主机和 HGX 资源。缺少 GPU 功耗时 GPU_W 返回 NA，该场景由离线测试模拟。

## 已确认型号的节点组

可在已核实为相同型号的组中设置下列变量。不要对异构 compute 组统一指定型号。

```ini
[xe9780:vars]
platform=hgx
oem=dell
gpu=b300
role=compute
```

组中还需列出实际节点。两台样本的 nodemacs 对比中，GET 从 6 次降至 1 次，耗时分别由 7.57 秒降至 2.92 秒、1.21 秒降至 0.36 秒，四行输出完全一致。现场 inventory.ini 未调整。

## 串口验收

`nodeconsole` 属于必验项 CAP-CONSOLE。IPMI SOL 已通过。临时启动 serial-getty@ttyS0 后收到匹配主机名的登录提示，未登录。Ctrl-] 退出码 0，SOL 占用位图 0000 → 0100 → 0000，已确认释放。服务已恢复 inactive/disabled，设备恢复 root:dialout 0660。整机认证待完成。仅有 SSH 登录、SOL 配置或模拟测试均不足以通过。

## 现场复核

BIOS SerialComm=Off、SerialPortAddress=Com1、FailSafeBaud=115200。核对 Linux /proc/tty/driver/serial、/proc/consoles 和 serial-getty 的实际映射。本机 ttyS0 为 0x3F8，ttyS1 为 0x2F8。已验证 ttyS0 用户态登录提示，未验证内核启动日志或永久配置。

未配置机型时，XE9780 识别由 5 次 GET 降至 3 次，显式资源选择优先。实测 nodemacs、nodefan、nodetemp、nodeeventlog 各 4 次，nodemon 7 次，带 PSU 策略 9 次。固件展开 85 项耗时 35.5 秒，保留并发分项读取。双系统只读查询区分主机和 HGX，写入仍使用原校验。

## 查询与介质验收

- 固件样本的 85 项由 46 个 HGX 资源、23 个 Installed、11 个 Current 和 5 个 Previous 组成。旧脚本只筛选 Current Version。按 ComponentType 分隔 RACADM 记录，按状态、FQDD 和版本比较多重集。DellSoftwareInventory 的 INSTALLED、CURRENT、PREVIOUS 分别对应 RACADM Current、Available、Rollback。98 条均唯一且一致。此核验独立于标准 Redfish 85 项列表，不证明升级或回滚动作。
- 同一节点单次对照，nodeinventory 从 13.63 秒降到 7.61 秒（89 GET），nodefw show 从 14.84 秒降到 13.21 秒（95 GET）。排序后分别核对 85 和 88 行，内容一致。计时仅供参考。
- nodenetboot 从 11 GET、5.74 秒降到 7 GET、2.65 秒。两个 PXE 项补齐槽号。按 RelatedItem 缩小查询范围，用 MAC 和物理端口复核。关联缺失、过期或错配时遍历网卡。换槽仅做离线模拟。
- BF3 读取 NetworkDeviceFunctions 下的 DellNetworkAttributes，InternalCpuOffloadEngine 为 Disabled 对应 NIC，Enabled 对应 DPU。两端口与 RACADM 一致。只读 pxe 查询四组 BIOS 字段，普通列表按启动项关联查询。average 保留旧入口，缺少 OME-PMP 时明确报告不支持。
- 测试介质仅含文本。服务已启用时直接使用，不重复设置。测试前确认双槽空闲，挂载后确认镜像名及 HTTP 读取，只卸载本次镜像，最终双槽为空。未验证启动、HTTPS 或禁用状态下的启用操作。

## 2026-12-15 验收范围复核

适用于 XE9780 计算节点，iDRAC 1.30.60.52、BIOS 1.9.16 标准布局。整机认证未完成。

| 标准 | 已有证据 | 边界与缺口 |
| --- | --- | --- |
| MODEL / ARCH / LAYER / ROUTE | Dell 资源选择、PXE 端口筛选由机型实现。自动识别、显式选择、其他厂商与 NVL 优先级有回归 | 其他厂商本轮仅离线验证 |
| READ / DATA / EVIDENCE | 251 条资源，22 项只读回放，清单与归档校验通过 | 精确请求认证覆盖 fan、psu、temp、inlet、monitor、macs、bios、bootorder、netboot、vm。其他动作分别核对默认入口、异常回退和现场请求后再登记 |
| CAP-MAC / BOOT | 双节点各 4 个 MAC、2 个 PXE 项，分别 4、7 GET。启动顺序回放 3 项 | 实机端口 1 网络启动通过。换槽仅模拟，未验证一次性覆盖与端口 2 故障回退 |
| CAP-FAN / PSU / BULK | 9 台成对读取、两台风扇控制见硬件验证记录。此次 jobs=2 两台均成功，风扇和电源每台分别 4、16 GET | 单台 PSU 策略切换已验证，未做断电或大规模资源压力测试 |
| CAP-POWER / CONSOLE | IPMI 和 Redfish 状态一致。SOL 交互已通过 | SSH 串口连接退出通过，未验证早期日志和电源控制 |
| CAP-BIOS / LOG / VM | BIOS 预览、BF3 状态、SEL 查询、HTTP 介质挂载及恢复 | base 已实测，BF3 控制暂缓。未清日志，HTTPS、服务开启和介质启动未验 |
| CLI / TRANSPORT / WRITE | 默认 BMC 信息三台、时间一台。单台 IPMI 已开启，真实状态查询成功，启用幂等路径在禁止写入条件下返回 unchanged，零 PATCH | IPMI 关闭到开启已验证，SOL 原为开启状态，双关闭联动仅模拟。未改权限，未重置 BMC |

## BIOS 和 UEFI 初始只读基线（变更前）

2026-12-15，单台 XE9780，Xeon 6767P，BIOS 1.9.16，BiosAttributeRegistry.v1_0_3。
nodebios 默认显示 SysProfileSettings（保留原 23 项）、ProcSettings（含 SubNumaCluster）、MemSettings 和 BootSettings 的可见直属属性。`#` 表示只读，空的 SetBootOrder 槽位省略。使用原有 BIOS 和 BiosRegistry 两次查询。
当前 552 个属性，Settings 无暂存值。RACADM 队列中 4 个 BIOS 配置作业和 1 个 BIOS 更新作业均已完成。

- `nodebios NODE base --dry-run` 和 `nodebios NODE opt --dry-run` 各 7 GET。两者仅建议将 SubNumaCluster 从 Enabled 调为 Disabled。ProcVirtualization 已关闭，SysProfile 已为 PerfOptimized。
- ProcPwrPerf 为 MaxPerf，在当前配置下只读。SysDbpm 和 OsDbpm 是另外两个选项。Turbo 开启，C1E 和 C States 关闭。未测试 OS 运行频率或负载性能。
- `nodebootorder NODE` 与 RACADM UefiBootSeq、当前和待生效 BootOrder 一致。BOSS Ubuntu 首位，随后为 BF3 两个 IPv4 PXE 端口。未启用启动覆盖。
- `nodenetboot NODE list` 查询端口，使用返回的实际值执行 `nodenetboot NODE prefer --slot SLOT --port PORT --dry-run`。两个端口分别预览各 12 GET。匹配项移到首位，未选项相对顺序不变。此阶段尚未开放写入。
- 预览前后当前和暂存的 BIOS 属性、Boot 对象均未改变。未暂存、创建任务、改序或重启，后续实测见下节。

`nodebmc NODE ipmi --set enable` 同时开启 IPMI over LAN 和 SOL。即使 IPMI 已开启也会补开 SOL，分别报告结果，保留权限和波特率。`--set disable` 仅关闭 IPMI over LAN。

## 2026-12-15 追加验收

- CAP-BIOS：实际执行 base，仅变更 SubNumaCluster。RACADM 单独创建任务后正常重启，任务完成 100%，Disabled、无待生效 BIOS 属性，双路 CPU 的 NUMA 节点从 4 个减为 2 个。未执行 opt 写入。
- CAP-BOOT：单端口 Redfish 暂存和恢复通过。撤销旧任务后再改双端口时，HTTP 200 却仍回读旧值。最终通过 efibootmgr 设置双端口优先。BootCurrent、BOOTIF 和网络内核路径共同确认从端口 1 启动。安装器写入引导记录后观察到硬盘优先，已用 efibootmgr 恢复双端口优先。未证明跨下一轮装机保持。
- 新 CLI：单机 prefer 按实际槽位和物理端口号排序，未选项保持相对顺序。apply 仅接收预设目标和明确确认的完整启动顺序。未配置机型的 jobs、apply --dry-run 和双端口预览分别为 6、9、12 GET，无写入。当前顺序与 Settings 有差异时不可盲目提交。控制链离线覆盖，实际任务由历史手动命令完成。
- CAP-CONSOLE：IPMI SOL 登录提示已验证。SSH 通过 console com2 收到串口连接提示，Ctrl-] 正常退出。网络内核 ttyS0 和 getty 已启用，earlyprintk 仍指向 ttyS1。
- 整机状态：分项验收。其余控制、激活后保持及物理批量的边界见上表。不得以本次只读复测代替新命令的控制认证。

实机补验：新 prefer 命令成功将残留的 Settings 对齐当前双 IPv4 顺序，独立 Redfish 与 OS 回读均为端口 1、端口 2、Ubuntu。BootCurrent 为端口 1。实跑 opt、apply、jobs 分别为 7、9、6 GET，目标已匹配，零写入、零新增任务、未重启。新 CLI 创建任务分支目前仅离线验证。

## 2026-12-16 离线复核与修复

以下两项已在 `8fe82f9` 修复并离线复测。实机清空 SEL 和 reseat 仍未验证。

按 [TEST-01](BMC-ADAPTATION-STANDARD.md#TEST-01) 复核提交 `120f4d6`。以下为模拟 HTTP 响应的结果，未执行实机操作。

- `nodeeventlog clear` 在 401、403、404、500 下仍返回退出码 0，其中 401、403 没有错误输出。
- Redfish POST、PATCH 遇到 307、308 会再次发送写请求，302 会转成 GET。`reseat` 的模拟 POST 只验证了调用次数，尚不能证明传输层只发送一次。

修复后用 tests/test_redfish_write_redirects.py 离线复测。POST 和 PATCH 收到 301、302、303、307、308 时均只发送一次并报错。首次写入可能已生效，重试前须核对设备状态。GET 跳转和 PATCH 202 任务地址保留。日志清理收到 307、401、403、404、500 时报告节点及状态码并非零退出，204 正常退出。本轮未操作实机。

## BIOS 作业队列补样

[单机复核](HARDWARE-VALIDATION.md#xe9780-单机只读复核--2026-12-15-utc)使用代码 `6ae38d5`，固件 1.30.60.52，BIOS 1.9.16。保留原 251 资源标准归档。JobService 不在公开快照范围内。

[脱敏作业字段](../tests/fixtures/xe9780-bios-jobs.json) 来自 `GET /redfish/v1/JobService/Jobs?$expand=*($levels=1)`，保留 37 项次序、状态和完成百分比，重新编号，非 BIOS 名称统一替换为 Other，去除现场消息和时间。SHA-256 为 `3485e54b2d1dfddfcb27a156e43d7f6f54cd5479bd0dd8a0e276063368b7cb2a`。`test_xe9780_recorded_jobs` 验证 BIOS 作业筛选、apply 预览和队列缺项拒绝，其他依赖由测试模拟。未验证真实建任务。
