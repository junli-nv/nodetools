# Dell PowerEdge XE9780 旧脚本对照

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

## Virtual AC Cycle

`nodepower <节点> reseat` 要求主机与机箱均为 Off。若机箱声明支持 `Chassis.Reset` 的 `FullPowerCycle`，优先使用它，**操作后预计自动开机**。未声明该类型时，才考虑已公布的 `DellOemChassis.ExtendedReset`，请求 `ResetType=PowerCycle` 和 `FinalState=Off`。两者均不可用时停止。提交后不会自动重试或改用另一种动作。

固件公开动作时校验目标及允许值。未公布的动作不会被调用。HTTP 成功只表示请求已受理。iDRAC 断连时结果未知，恢复后先检查电源状态与生命周期日志，不自动重发。离线用例模拟关机状态和 POST 响应，实机验收待做。

参考 [Dell Virtual AC Cycle](https://www.dell.com/support/kbdoc/en-ap/000175625/how-do-i-reset-and-drain-power-of-my-dell-poweredge-server) 和 [iDRAC10 1.30.xx 用户指南第 65 页](https://manuals.plus/m/83947af4ab483f0e34e9cf2c7d6dbb67c801ee50b2bfb7f6735a771113298f12_optim.pdf#page=65)。

## 2026-12-16 离线复核与修复

以下两项已在 `8fe82f9` 修复并离线复测。实机清空 SEL 和 reseat 仍未验证。

按 [TEST-01](BMC-ADAPTATION-STANDARD.md#TEST-01) 复核提交 `120f4d6`。以下为模拟 HTTP 响应的结果，未执行实机操作。

- `nodeeventlog clear` 在 401、403、404、500 下仍返回退出码 0，其中 401、403 没有错误输出。
- Redfish POST、PATCH 遇到 307、308 会再次发送写请求，302 会转成 GET。`reseat` 的模拟 POST 只验证了调用次数，尚不能证明传输层只发送一次。

修复后用 tests/test_redfish_write_redirects.py 离线复测。POST 和 PATCH 收到 301、302、303、307、308 时均只发送一次并报错。首次写入可能已生效，重试前须核对设备状态。GET 跳转和 PATCH 202 任务地址保留。日志清理收到 307、401、403、404、500 时报告节点及状态码并非零退出，204 正常退出。本轮未操作实机。

## BIOS 作业队列补样

[单机复核](HARDWARE-VALIDATION.md#xe9780-单机只读复核--2026-12-15-utc)使用代码 `6ae38d5`，固件 1.30.60.52，BIOS 1.9.16。保留原 251 资源标准归档。JobService 不在公开快照范围内。

[脱敏作业字段](../tests/fixtures/xe9780-bios-jobs.json) 来自 `GET /redfish/v1/JobService/Jobs?$expand=*($levels=1)`，保留 37 项次序、状态和完成百分比，重新编号，非 BIOS 名称统一替换为 Other，去除现场消息和时间。SHA-256 为 `3485e54b2d1dfddfcb27a156e43d7f6f54cd5479bd0dd8a0e276063368b7cb2a`。`test_xe9780_recorded_jobs` 验证 BIOS 作业筛选、apply 预览和队列缺项拒绝，其他依赖由测试模拟。未验证真实建任务。

### 配置 PXE 前检查 BF3 端口协议

适用于单张双口 BlueField-3 的 XE9780。先执行 `./nodebios NODE bf3-stat`。
`Mode` 是当前协议，`Pending` 是待生效协议。双口都为 Ethernet 且无待处理配置时，可直接配置 PXE。

- 从 IB 切换到以太网，执行 `./nodebios NODE bf3-eth`。
- 从以太网切回 IB，执行 `./nodebios NODE bf3-ib`。依赖该卡的 Ethernet PXE 将受影响。

两条设置命令均请求两个端口在下次重启时生效，不自动重启，不支持 `--dry-run`。
已有相同 OnReset 配置时跳过。若部分失败、存在冲突或任务异常，先核对 `bf3-stat` 和 iDRAC 作业，暂停重启。
确认两个端口配置及作业正常，排空业务后执行 `./nodepower NODE cycle --backend redfish`。
启动完成后复查 `./nodebios NODE bf3-stat`。切到 Ethernet 后用 `./nodemacs NODE` 确认槽位，再配置 `nodenetboot`。
旧命令 `bf3-status` 和 `bf3` 涉及 DPU/NIC 工作模式，与端口协议独立。
当前仅完成实机状态查询验证，双向切换及重启生效待实机验收。

### 临时进入 BIOS 和持续网络启动

- 仅下次进入 BIOS，执行 ./nodeboot NODE bios --backend redfish。
- 仅下次使用 PXE，执行 ./nodeboot NODE pxe --backend redfish。
- 持续使用 PXE，执行 ./nodeboot NODE pxe --persistent --backend redfish。
- 取消覆盖，执行 ./nodeboot NODE clear --backend redfish。

按设备实际支持的模式设置。命令不重启，不修改 BootOrder。回读失败时先核实当前覆盖状态。持续 PXE 不指定网卡，需要指定网卡时使用 nodenetboot prefer。
