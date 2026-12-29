# 实机验证记录


## 验证记录导航 / Validation navigation

下列链接定位具体日期和范围；旧失败、当时无法访问的环境与后续重试分别保留。当前逐机型概览见[支持目录](SUPPORTED_PLATFORMS.md#refactor-acceptance)，不是所有机型都在最新代码上重新实测。

The links identify dated evidence, not universal current-code certification. Earlier failures and later retries remain separate; see the [model overview](SUPPORTED_PLATFORMS.md#refactor-acceptance).

| 范围 / Scope | 记录 / Evidence |
| --- | --- |
| HPE DL325 / DL380 | [DL325](SUPPORTED_PLATFORMS.md#hpe-dl325) · [DL380](SUPPORTED_PLATFORMS.md#hpe-dl380) |
| Dell XE9780 | [read/control boundaries](DELL-XE9780.md) |
| SMC / Aivres-KAYTUS HGX B300 | [2026-12-16](#hgx-b300-20261216): six firmware/BIOS layouts, representative reads and bulk sensor results |
| SMC GB300 and paired shelves/switch | [2026-12-16](#smc-gb300-20261216): scoped field checks and unresolved shelf exceptions |
| Wistron GB300 rack | [2026-12-16](#wistron-gb300-20261216): compute, NVSwitch and shelf CLI checks |
| Lenovo GB300 / original role checks | [preserved baseline](NVL-VALIDATION.md) |
| B200 / remaining model evidence | [per-model status](SUPPORTED_PLATFORMS.md#refactor-acceptance) and the dated records below |

[文档索引](README.md) · [当前开发指南](DEVELOPMENT.md)

本页按验证日期记录机型、固件、覆盖范围、结果及剩余缺口。各项结论适用于对应记录中的代码版本和设备范围。精确请求认证见 certified-reads.json，原始资料见 hardware/MANIFEST.json；产品归属见 [NVL 历史验证范围](NVL-VALIDATION.md)。

### Wistron GB300 NVL 实机接口

Wistron `GB300 Bianca PDB`（BMC `01.05.26.0305`）的主系统是 `Systems/system`，
关联管理器为 `Managers/BMC_0`。独立的 `Systems/HGX_Baseboard_0` 由
`Managers/HGX_BMC_0` 管理，并公布 GPU 资源。固件可能把同一个模块序列号
填到多颗 GPU 上。此时 `nodeinventory --gpu` 将逐卡序列号标为缺失，并显示逐卡 UUID。

实测 `nodebmc info/time`、`nodefw show`、`nodemon` 和配套 Delta 电源架的
`psfan` 都能读取数据。`nodemon` 读取托盘总功率及两路 PDB HSC 功率。
`nodebios --set` 可写入 pending，再恢复原值。当前固件不具备 `base` 和 `bf3`
预设需要的字段。PXE 验证用 `nodenetboot prefer --mac` 提升一个端口并回读完整
`BootOrder`，然后恢复原顺序，并确认已有的启动覆盖保持原值。

#### Wistron GB300 默认直读验收

计算托盘 inventory 配置 platform=nvl gpu=gb300、oem=wistron、role=compute 后，默认主系统使用 Systems/system。显式 system_id 仍优先。MAC 正常路径使用 2 次 GET，返回 7 条 PXE IPv4 记录和 3 条 BMC 接口记录。展开不可用时只回退到同一系统的 BootOptions 集合。

| 设备与 BMC 固件 | 命令 | GET / NVOS 查询 | 读数 |
| --- | --- | ---: | ---: |
| Wistron GB300 Bianca PDB 01.05.26.0305 | nodefan / nodepsu / nodeinlet / nodemon | 1 / 2 / 1 / 4 | 16 / 2 / 1 / 4 |
| Delta NVIDIA_PMC 3.1.6 | psfan / pspsu | 1 / 13 | 12 / 6 |
| NVIDIA N5500_LD 88.0002.1961 | nvswpsu / nvswtemp | 1 / 1（NVOS） | 1 / 8 |

nodepsu 默认输出两路 HSC 输入功率；--details 保留完整的功率、电流、电压和温度遥测。Delta 的 13 次请求包含集合、六个 PSU 详情和六个 Metrics。

| 设备 | 新增直读验收项 | GET | 输出 |
| --- | --- | ---: | --- |
| Wistron GB300 | `nodetemp` | 14 / 16 | 57 项，其中 4 或 6 项 SSD 传感器确认缺席 |
| Wistron GB300 | `nodeinventory --details` | 45 | 2 条系统和 43 条机箱身份，用时 22.7 秒 |
| Wistron GB300 | `nodeeventlog bmc` | 1 | BMC 返回空事件集合 |
| Delta NVIDIA_PMC | `pstemp` / `pspower` / `pseventlog` / `psinventory` | 1 / 1 / 3 / 1 | 33 条温度、1 条电源状态、5 条事件、4 条固件记录 |

硬件清单先获取完整的机箱成员，再用四路并行请求读取身份，所有请求共用节点超时。实机的机箱展开分页会漏成员。直读按平台、厂商、角色和代际选择。

在单台空闲托盘的 Slurm 独占分配上实测风扇 `max` 和 `auto`，16 个转子均为 OK。初始 13,845–25,869 RPM，最大模式 28,912–33,897 RPM，恢复自动后 13,845–23,976 RPM。

单机架批量验收覆盖 18 台计算托盘、8 台电源架和 9 台 NVSwitch。1,008 台 Wistron 计算托盘经复测后，风扇和 HSC 均通过 846 台。`n03–n10` 和 `p08` 的 162 台 BMC 连接超时。

[GB300 NVL 归档清单](hardware/MANIFEST.json) 记录部分快照和定向补采数据。事件正文留在私有验收记录中。


### HGX B300 实机接口

Supermicro `SYS-822GS-NB3RT`（BMC `01.12.02.03`）使用主机机箱 `Chassis/1`，
其 GPU 底板还报告 HSC/HSCC。`nodepsu` 对主机电源按序列号合并新旧资源。
Aivres/KAYTUS `KR9288-X3-A0-F0-01`（BMC `2.03.ef`）使用 `Systems/1`
和 `Managers/1/VMMService`；`Systems/NV` 提供 GPU 序列号。
两款机器已实测 BIOS 暂存、PXE 设置和风扇切换。Supermicro 写入 `Bios/SD`。SYS-822GS-NB3RT 的 `base` 区分待生效值和当前值，
等待固件同步后单独执行电源循环，再读当前值。[Supermicro FAQ 40119](https://www.supermicro.com/en/support/faqs/faq.php?faq=40119)

KR9288 写入 `Bios/Settings` 时需要父 `Bios` 的 ETag。Supermicro 的介质
`stop URL` 按精确 URL 分离指定槽，固件可能保留 URL 配置。挂载需等待 Redfish 任务成功并核对 `Inserted`。实机上，KR9288 完成了 NFS 挂载、推出和原挂载恢复，Supermicro 通过 Apache 标准 HTTP 端口完成了 ISO 插入和推出。KR9288 的 `nodenetboot prefer` 把 `NetworkBbsPriority` 写入 `Bios/Settings`，使用父 `Bios` 的 ETag；`status` 可以读回待生效顺序。此操作调整网络启动组内的顺序，硬盘与网络启动组的相对位置保持原样。


#### HGX 只读命令实机记录

HGX390（KAYTUS KR9288-X3-A0-F0-01，BMC 2.03.ef）与 HGX654
（Supermicro SYS-822GS-NB3RT，BMC 01.07.04.00）按上表逐项巡检。
两台均通过可达性、传感器、监控、电源状态、BIOS 当前/待生效、启动项、
网卡、虚拟介质、FRU、BMC 信息和时钟、任务列表及详情。
HGX390 的 BIOS 待生效区为空，任务详情使用 BMC 返回的 BIOSSetup；
HGX654 的任务详情使用 ID 1。

HGX390 的事件日志、完整清单、固件列表和固件任务查询通过。
HGX654 复测通过。`nodeeventlog status` 用分页读取全部 4096 条记录。
`nodefw show` 和兼容入口 `nodeinventory` 共用固件读取，分页展开全部 80 个成员。
`nodefw show` 还包含 BIOS 和 BMC 资源摘要。`nodefw status` 返回 4 个任务。


#### HGX 直读覆盖表

两款 B300 实机分别用自动发现和显式 inventory 配置验收
（`platform=hgx`、`oem=smc` 或 `oem=aivres`）。
传感器 ID、名称和输出字段一致。确认机箱覆盖后，可设 `temp_chassis_id=1`
读取 `Chassis/1/Thermal`。固定端点无读数时，温度采集会回退到发现路径。

| 机型或适配器 | 适配器内置直读 | 实机风扇 | 实机 PSU | 实机温度 |
| --- | --- | --- | --- | --- |
| Supermicro SYS-822GS-NB3RT | fan, PSU, temp, inlet, monitor, compute MAC | 6 (6 → 1) | 6 (13 → 8) | 35 (91 ‡ → 1) |
| Aivres/KAYTUS KR9288-X3-A0-F0-01 | fan, PSU, temp, inlet, monitor, compute MAC | 40 (6 → 1) | 8 (6 → 1) | 71 (12 → 1) |
| AMI HGX | fan, PSU | 待验收 | 待验收 | 待验收 |
| BYD HGX | fan | 待验收 | 待验收 | 待验收 |
| Compal HGX | fan, PSU | 待验收 | 待验收 | 待验收 |
| Dell HGX | fan, PSU, temp | 待验收 | 待验收 | 待验收 |
| Gigabyte HGX | fan, PSU | 待验收 | 待验收 | 待验收 |
| Lenovo HGX | fan, PSU | 待验收 | 待验收 | 待验收 |
| Netweb HGX | fan, PSU | 待验收 | 待验收 | 待验收 |
| NVIDIA DGX B200/B300 | fan, PSU | 待验收 | 待验收 | 待验收 |

单元格为传感器数及自动发现 → 直读的 Redfish 调用数。
‡ Supermicro 自动发现的 91 次调用中，节点时限内收到 33 次 HTTP 响应。
它的 35 个温度传感器中有 1 个在两种路径下都无数值。
其他机型和命令仍需逐项实机验收。



<a id="smc-gb300-20261216"></a>

### 2026-12-16 SMC GB300 配套与只读抽查

本集群的 SMC GB300 计算托盘（GB NVL，70.02.02.01）配套 NVIDIA N5500_LD
（88.0002.1962）和 Lite-On PF-1333-7RB、PF-1333-9RB（r1.3.9）。
型号和固件依据 11 月归档及本次抽样，仅适用于该集群，不能据此固定所有 SMC 的设备分派。

- 计算托盘的 nodeinventory 和 nodemon 读取成功。补充回放样本覆盖 HGX 基板、
  4 个 GPU、3 个虚拟介质成员和 BIOS Settings，未验证写入。
- NVSwitch 温度可通过 NVOS 读取。一台 BMC 要求改密，另一台返回 88.0002.1962。
- 对显式指定 chassis_id 的电源架，nodefru 优先读取指定机箱。清单抽样 16 台，
  两种型号各 8 台均返回序列号。另复查 7 台历史异常，5 台全 6 路 NA，
  1 台缺 1 路且保留其余读数，1 台 HTTP 401。未逐台复核历史 23 台异常。

### 2026-11-28 SMC GB300 归档与批量复核

新增四份脱敏主归档：SMC GB NVL `70.02.02.01`、Lite-On PF-1333-7RB /
PF-1333-9RB `r1.3.9`、NVIDIA N5500_LD `88.0002.1962`。清单与 SHA-256
位于 `hardware/MANIFEST.json`。宽扫是部分覆盖，清单保留停止原因、未采数量和传输错误；
全部已认证 Redfish 正常路径响应齐全，按生产 Runner 验证读数和精确请求。
NVSwitch HSC 来自 NVOS，不把它当作 Redfish 回放成功。

同一组 528 台 powershelf、实际 `--jobs 200` 成对复核：风扇和 PSU 均为
505 台完整、23 台失败；各轮 528 台结果全部增量交付、未关闭连接数为 0。
风扇 552 请求 / 4.34 秒 / CPU 7.99 秒；PSU 561 请求 / 4.70 秒 / CPU 8.16 秒；
各轮最大 RSS 33864 KiB。失败集合一致：16 连接超时、1 认证失败、5 空读数、1 缺一路。
失败未解决，不能宣布全量适配完成。现场逐台证据和 inventory 备份保留在受限目录，
不提交现场主机名、凭据或原始日志。

认证清单新增或修改后，自动测试要求相应型号/固件已有归档或明确列出的补采缺口，
防止只增加认证结论而遗漏归档。生产设备构造的身份读取异常现在也关闭已创建的连接；
异常语义不变，认证失败和中断均有回归测试。


## Read audit checkpoints

以下为原审计记录；最初检查点自动测试为 430 项，仅代表当时版本。未执行设备写入。
后续 B200 补采记录更新了最初的样本缺口，不自动关闭其他认证缺口。

## Last hardware batch before this checkpoint

All runs used 200 workers, a 3-second request timeout and a 5-second node
budget. Every selected node produced a recorded outcome.

| Read | Selected | Complete | Incomplete | Failed |
| --- | ---: | ---: | ---: | ---: |
| Powershelf PSU | 290 | 283 | 4 | 3 |
| Powershelf PSU-module fans | 290 | 283 | 4 | 3 |
| Compute HSC power proxy | 200 | 198 | 0 | 2 |
| Compute fans | 200 | 198 | 0 | 2 |

Powershelf failures: two connection failures and one authentication failure.
Incomplete: one shelf reports five modules, three report empty PSU and fan
collections. Two empty shelves were checked through both published chassis
aliases: legacy Power and modern PowerSupplies returned HTTP 200 with zero
modules. The underlying cause is unresolved; missing data does not prove
physical module absence or failure. Both compute failures were connection
timeouts. Overall hardware acceptance has not passed.

NVL compute nodepsu reports two HSC power readings, not physical PSUs.
Compute fan output has eight PWM and sixteen rotor RPM readings, not
24 physical fans. Lite-On shelves report six PSU-module fans.
NVSwitch fan commands and routine fan probes are excluded. The tested N5500
uses NVOS lm5066i input telemetry; output watts are not fabricated.
Only one NVSwitch HSC sample was validated; multi-node acceptance is pending.

Normal Lite-On pspsu uses one legacy Power GET with stable slot IDs.
--details uses eight GETs to merge modern identity and legacy input power.
Site inventory, credentials, raw captures and per-node results stay private.

### 2026-12-05 当前站点 HGX B200 证据缺口

仓库认证索引无 B200 / SYS-822GS-NBRT 记录；归档只有 HGX B300 和
NVL GB300，没有 HGX B200 样例。Supermicro HGX fan/psu 的
legacy_unreviewed 项不能作为本站认证。本次尚未重新读取本站设备身份、
固件，也未完成能力或批量实机验收。本站认证与样例覆盖保持未完成。
后续先核实型号/固件范围，再逐组合采集、脱敏、校验、回放及配套验收。

### 2026-12-05 HGX B200 样例补采与全站只读核对

已补存 SYS-822GS-NBRT / BMC 01.07.07.00 两份脱敏样例：
正常开机，以及确认关机时风扇 NA/Absent、PSU 输出 0 W。
归档位于 hardware/smc/hgx/sys-822gs-nbrt/redfish-archives，配套型号清单、总索引、SHA256SUMS
与 tests/test_b200_archived_evidence.py 的生产 Runner 回放。
此前“无 B200 归档”的缺口已补；全平台认证仍未完成，不新增 verified 声明。

库存 364 台全部纳入，348 台取得上述型号与固件，16 台身份未确认。
并发 64：风扇 256 台完整、92 台 NA/Absent、16 台访问失败；
PSU 348 台各 6 模块完整，16 台访问失败（12 台 HTTP 401、4 台连接超时）。
92 台风扇缺值不直接推定硬件故障；样例节点已确认关机，其余节点电源状态未逐一核实。
5 个风扇读数是固件聚合通道，不能作为物理转子数量。
正常请求：配置身份后风扇 1 GET、PSU 8 GET；原库存各多 5 次身份请求。
使用独立受限验收库存，未修改现场 inventory.ini；未执行设备写操作。
原始响应、来源/时间/提交/哈希及逐节点批量 JSONL 保存在受限验收目录。
观测样例和回放不替代其他能力、其他固件、写操作及失败节点的独立验收。


### 2026-12-13：SMC / Aivres-KAYTUS 最新代码真机复测

本次是已有功能的只读真机复测，复用既有离线验证，不扩大为新机型认证或全量 Redfish 归档。起始代码为 `59d8e7f`；复测中修复了 PSU 别名合并和空日志判定。BMC 未执行配置写入、清日志、复位、升级或重启。原始响应、节点对应关系和逐命令记录保留在受限运维目录。

覆盖 266 台：210 台 Supermicro `SYS-822GS-NB3RT`、56 台 KAYTUS `KR9288-X3-A0-F0-01`，均为本次实机识别的 HGX B300；没有新增 B200、NVL 或 AMD 真机验收。

| 厂商 | BMC 固件 | BIOS | 台数 |
| --- | --- | --- | ---: |
| SMC | 01.12.02.03 | 2.0 | 88 |
| SMC | 01.07.04.00 | 2.0 | 114 |
| SMC | 01.12.05.00 | 2.0 | 2 |
| SMC | 01.07.04.00 | 1.5 | 6 |
| KAYTUS | 2.03.ef | 04.00.07 | 53 |
| KAYTUS | 2.03.ee | 04.00.07 | 3 |

六组代表机的风扇、电源、温度、进风温度、监控、MAC 和固件查询均完成配置路由复测。BIOS 当前值、待生效值、电源状态、启动顺序、网络启动、虚拟介质及 BMC 信息等也已读取。原 inventory 有 12 台未配置 OEM，记录了其发现流程开销；配置路由验证使用临时 Host 参数，不修改原 inventory。

最终配对批量读取采用 `jobs=24`，实际每请求 Redfish 超时 30 秒、节点预算 60 秒；所有选定节点均返回结果，传输关闭纳入批量检查。下表“完整”表示预期数值读数齐全；硬件健康状态按告警另行评估：

| 厂商 / 命令 | 读数完整节点 | 每节点预期条数 | GET 数 | 秒 |
| --- | ---: | ---: | ---: | ---: |
| KAYTUS fan | 56/56 | 40 | 106 | 4.809 |
| KAYTUS PSU | 55/56 | 8 | 106 | 12.418 |
| SMC fan | 209/210 | 6 | 220 | 2.840 |
| SMC PSU | 208/210 | 6 | 1683 | 7.710 |

进程峰值 RSS 为 107176 KiB。数值缺口涉及一个 KAYTUS PSU 故障节点、一个 SMC 风扇和 PSU 均报告 Absent/NA 的节点，以及一个仅返回五个 PSU 的 SMC 节点。另有零转速和 PSU Critical/Warning，保留为设备告警，不能因解析成功而判健康。BMC 报告 Absent 不构成物理缺件或关机的证明。

BIOS 检查：210 台 SMC 的 SNC、CPU 虚拟化均关闭；其中 68 台当前值匹配全部八项 opt 目标，142 台存在差异，未自动修改。KAYTUS 均关闭 SNC，但两台 CPU 虚拟化仍开启。四组 SMC opt 只读预览成功；两组 KAYTUS 固件未公布 BIOS Attribute Registry，预览按安全校验拒绝，未绕过允许值检查。OS 中每插槽一个 NUMA 域及实际配置生效未在本次 BMC 只读范围验证。

保留的限制：SMC 四组代表机的 `nodeinventory --details` 在默认 60 秒节点预算内未完成；一组 KAYTUS 首次清单查询有超时。空事件日志现以 HTTP 200、空 Members 和显式零计数确认，避免误报；已有 HMC 日志变体复用主机日志，不能据此声称独立 HMC 来源已验证。控制动作、交互功能和性能未验证。

已有资料足以支持本次读取与 BIOS 检查，后续未继续补采无关接口。SMC 缺序列号时的新旧 PSU 视图重复计数问题，以脱敏的两响应定向样例和 CLI 回归保留；该样例不是完整设备备份。

2026-12-13 后续 BIOS 适配：逐项选择后，KAYTUS BMC 2.03.ef 与 2.03.ee、BIOS 04.00.07 的 opt 只读预览均返回 0，各 11 次 GET，耗时 3.684/4.000 秒。生成 7 项目标，明确排除 LLC Dead Line Alloc、Stale AtoS 和编码未确认的 EPB；此前因缺少选项说明而整体拒绝的问题已在预览中解决。未执行 BIOS 写入、重启或性能验证。


### 2026-12-14：SMC B300 / Aivres-KAYTUS nodemon 补漏

起始代码 0ba1c8e。六台代表机使用原 inventory、默认入口运行单次 nodemon；
覆盖 SMC 01.12.02.03/BIOS 2.0、01.07.04.00/BIOS 2.0 与 1.5、
01.12.05.00/BIOS 2.0，以及 KAYTUS 2.03.ef/2.03.ee。
六台均返回进风温度、整机功耗、GPU 总功耗和风扇 RPM 最小/最大值，
整批 2.099 秒，无 BMC 写入。正常配置 SMC 为 3 GET，KAYTUS 为 1 GET；
未配型号的一台 SMC 经身份识别为 8 GET，其单独 CSV 也验证通过。

修复 SMC B300 GPU 功耗被固定置空，以及标准机箱选择导致退回旧监控流程。
GPU 功耗为可选项：缺失只显示 NA，不报 GPU_W unavailable，不判采样失败。
其他必要指标仍独立检查，零 RPM 不丢弃。已知机型 Redfish 导出优先采集
该监控依赖，避免相同漏项。

机器 Redfish 归档按正常日期版本更新，没有新增 nodemon 专用类型；
旧冻结归档保留，新版记录历史来源与 GPU 补充时间。SMC NVL 的同类归档缺口
使用仓库已有匹配固件实测响应补齐，没有重新访问 NVL 机器。
本次仅证明上述代表机与离线契约，不代表全部设备硬件健康或新增整机认证。

## GB300 NVL 只读核验 · 2026-12-14

采集基线为 2c0cb81。仓库根目录运行 python3 -m pytest -q tests/test_read_audit_replay.py。下表为首轮实测，所有入选设备均已结束查询。

| 命令 | 通过 / 入选 | 并发 | 每台读数 | 请求数 | 耗时（秒） | P95（秒） | 最慢（秒） | CPU（秒） | 峰值 KiB |
|---|---|---|---|---|---|---|---|---|---|
| psfan | 376 / 376 | 48 | 12 | 1848 | 8.01 | 1.1252 | 1.1817 | 2.261 | 18432 |
| nvswpsu | 422 / 423 | 24 | 1 | 836 | 16.398 | 0.9648 | 3.0898 | 0.56 | 18432 |
| nodefan | 846 / 846 | 64 | 16 | 874 | 12.046 | 1.101 | 7.8406 | 1.933 | 18432 |
| pspsu | 376 / 376 | 48 | 6 | 6728 | 23.761 | 3.0911 | 3.1341 | 6.127 | 18432 |
| nodepsu | 846 / 846 | 64 | 2 | 1692 | 9.005 | 0.766 | 3.2421 | 2.129 | 36864 |

三份代表机快照按资源记录时间。43 个离线用例验证返回行数，另有五份异常样本。日志、任务原文、IPMI、UPHY 和健康命令不在回放范围。NVOS 响应独立保存。

清单 1960 台，1645 台身份完整，9 架 315 台未响应。每种已确认型号和固件选一台完整检查。批量结果记录接口可读性，设备健康状态按告警另行评估。

- 计算托盘 846 台风扇、供电均完整。五项监控首轮 833 台完整，其余 13 台复测恢复。温度首轮 833 台通过，复测恢复 9 台，再单独验证恢复 2 台，最终 844 台符合 57 字段规则，含允许为空的 4 项。另两台有额外 SSD 传感器缺失或聚合接口无响应。显式 Redfish 电源状态须指定 system_id=system，IPMI 独立验证。
- 交换托盘 423 台。NVOS HSC 422 台通过，1 台权限拒绝。另 1 台 BMC 温度仅两项，NVOS 八项可读。代表机 NVOS 25.02.4347，UPHY 144/144。HSC 遥测须通过对应 BMC 或 NVOS 接口单独核查。
- 电源架 376 台 PSU、风扇和温度字段完整。两台 5 号 PSU 持续 Critical / Disabled，输出 0 W。通用固件接口访问 Systems 返回 400，psinventory 读取四组件成功。

## Dell PowerEdge XE9780
2026-12-22 单台 XE9780 只读验证。nodemacs 增加一次 NetworkAdapters 展开查询以发现 IB 端口。保留两个 Slot 1 Ethernet 口，追加 Slot 6 BlueField-3 两个 IB 口，地址与 AssociatedNetworkAddresses 一致。未列出板载 IB。其他代际和混装仅离线测试。

2026-12-22 单台 XE9780 只读复查。EthernetInterfaces 展开及单口详情均缺少 Slot 6 两口的 MAC，NIC 设备功能返回 404。nodemacs 从 InfiniBand.Slot.6 对应 NetworkPorts 的 AssociatedNetworkAddresses 补齐两个地址，端口 2 与本次启动的 BOOTIF 一致。Slot 1 两行保持原值，共四行。Slot 6 的 UEFI 路径、速率仍为空，未验证实时协议模式或修改启动设置。

2026-12-15 复测 XE9780，9 台全部通过。nodefan 共 180 路转速（3.699 秒），nodepsu 共 108 个电源（3.901 秒）。CAP-CONSOLE IPMI SOL 已通过。临时启动 serial-getty@ttyS0 后收到匹配主机名的登录提示，未登录。Ctrl-] 退出码 0，SOL 占用位图 0000 → 0100 → 0000，已确认释放。服务已恢复 inactive/disabled，设备恢复 root:dialout 0660。

iDRAC 1.30.60.52，BIOS 1.9.16。标准快照包含 251 个资源记录，22 项只读回放与实机行数一致，包含 85 条固件记录和 127 个主机传感器。以太网样本有 4 个 MAC，8 个 InfiniBand 端口单独计数。HGX 样本读到 8 张卡的 24 个遥测值。

10 节点 nodemon 从 15.43 秒降至 5.78–6.22 秒，9 台提供 GPU 功耗。已指定机型时 BIOS 查询约 1.74–1.92 秒。10 节点批量审计读到 200 个风扇和 120 个电源，分别耗时 4.69 和 4.45 秒。

两台机器各 20 个风扇，分别在 21.8 和 66 秒观察到全部 PWM 达到 100%。恢复 Off 后分别约 34 和 54.5 秒观察到下降。保留原散热配置，未重启。上述时间仅为观测值。认证范围以 certified-reads.json 为准。

[PSU / BIOS / BlueField coverage](DELL-XE9780.md)

### XE9780 追加验收，2026-12-15

明确配置机型的 InfoRunner 实机和回放一致。BIOS 2 GET、89 行，启动顺序 2 GET、3 行，PXE 列表 5 GET、2 行，虚拟介质状态 2 GET、2 行。251 个资源的单份基线保留原 SNC 与启动顺序，增补可见 BIOS 属性和网卡关联。本固件已有 10 项精确读取契约。

base 暂存 SNC Disabled，另用 RACADM 手工建任务。重启后 NUMA 从 4 个变为 2 个。后续网络启动由 BootCurrent 和网络内核路径确认使用 BF3 端口 1。双端口排序用 efibootmgr 设置，iDRAC Settings 仍保留旧顺序。SSH 串口连接与退出通过。新建任务和 PXE 暂存流程已有离线测试，整机认证未完成。

实机补验：新 prefer 命令成功将残留的 Settings 对齐当前双 IPv4 顺序，独立 Redfish 与 OS 回读均为端口 1、端口 2、Ubuntu。BootCurrent 为端口 1。实跑 opt、apply、jobs 分别为 7、9、6 GET，目标已匹配，零写入、零新增任务、未重启。新 CLI 创建任务分支目前仅离线验证。

[离线验收与实机缺口](SUPPORTED_PLATFORMS.md#refactor-acceptance)

### XE9780 单机只读复核 · 2026-12-15 UTC

代码 `6ae38d5`，Dell HGX B300，Xeon 6767P，BIOS 1.9.16，iDRAC 1.30.60.52。单台，未重启、未写配置。28 项内置审计均返回数据，另查 15 项状态和预览。两轮记录的 425 次 Redfish GET 均为 200。IPMI 单独确认电源 On。本轮审计使用单请求 20 秒、单节点 90 秒，耗时仅代表本轮。

- 24 项无需通用发现。另 4 项进入发现，inventory/details 36.80 秒、inventory/gpu 15.07 秒、fru 0.93 秒、fw/show 10.58 秒。未将这些路径认定为固定端点。
- 风扇 20、PSU 12、温度 12、MAC 4、GPU 8。每卡 GPU 温度、HBM 温度、功耗各 8 项可读。nodemon 1.32 秒，GPU_W 约 1466 W。PSU 为 A/B Grid Redundant，健康 OK。系统健康汇总 OK。
- 双口 BF3 均配置 NIC。Current 与 Settings 均为端口 1 IPv4、端口 2 IPv4、Ubuntu。SNC 和处理器虚拟化关闭，PerfOptimized，无 pending。5 个 BIOS 作业完成，另有 5 个 SupportAssist 采集任务异常。两个虚拟介质槽均空。
- 既有 251 资源标准样本哈希通过。22 项公开回放行数与现场一致。P2P Bridge 版本和历史固件条目有差异。受限记录断网复现 28 项请求路径与状态码集合（含重复次数）、行数、传感器读数和审计状态。SEL、任务正文及现场标识仅留受限记录。作业字段投影见 [Dell 记录](DELL-XE9780.md)。
- 本次未新验控制台交互、AUX reseat、清日志、BF3 切换、BIOS 创建任务、PXE 第二端口故障切换或批量控制。保留此前各项实测边界。


<a id="hgx-b300-20261216"></a>

### 2026-12-16：整改后 SMC / Aivres-KAYTUS 只读复测

起点 `448e533`，配合本次介质状态及快照路径修复。复用现场 inventory.ini；
迁移为 gpu、bmc_username 及独立 IPMI 凭据字段，保留全部地址和凭据，
补齐 12 台缺少的标签，权限 0600。旧字段未恢复、未增加兼容别名。
现场库存、原始响应、完整日志及来源对应关系只留在受限记录，不提交。

全部 266 台身份实读确认：210 台 SMC SYS-822GS-NB3RT，56 台 KAYTUS
KR9288-X3-A0-F0-01。覆盖如下六组，另用 aivres 标签的代表机核对相同布局：

| BMC / BIOS | 节点数 |
| --- | ---: |
| SMC 01.12.02.03 / 2.0 | 88 |
| SMC 01.07.04.00 / 2.0 | 114 |
| SMC 01.12.05.00 / 2.0 | 2 |
| SMC 01.07.04.00 / 1.5 | 6 |
| KAYTUS 2.03.ef / 04.00.07 | 53 |
| KAYTUS 2.03.ee / 04.00.07 | 3 |

七台代表机各执行 28 个只读审计用例，覆盖风扇、PSU、温度、进风、监控、
电源状态、各日志入口、固件/硬件/GPU 清单、MAC、BIOS 当前及待生效、
启动顺序、PXE、介质、BMC 信息/时间、FRU 和任务。
另经实际 CLI 核对各组 opt --dry-run、连续两次 nodemon、电源默认及
显式 IPMI/Redfish 后端、nodebmc ipmi；IPMI power status 与 sol info 均返回。
只查 SOL 配置，没有进入串口；不将其记成交互验收。

| 成对批量检查 | 完整 / 选中 | 每台预期读数 | GET | 秒 |
| --- | ---: | ---: | ---: | ---: |
| KAYTUS fan | 56/56 | 40 | 56 | 3.388 |
| KAYTUS PSU | 55/56 | 8 | 56 | 11.303 |
| SMC fan | 209/210 | 6 | 210 | 4.014 |
| SMC PSU | 208/210 | 6 | 1673 | 15.257 |

并发沿用现场 24；532 个节点/能力结果逐项保存，全部连接已关闭，
进程峰值 RSS 35892 KiB。读取完整性与硬件告警分别记录。
HGX436 的 PSU5 缺有效读数；HGX504 的六组风扇和 PSU 均不可读；
HGX613 仅上报五个 PSU。保留这些故障/缺口，不推断物理缺件或机器关机。
全体 nodemon 266/266 行，14.430 秒，无额外缺值提示。
八台 GPU_W 为 NA：HGX504/HGX663 定向复查 HTTP 503；
HGX538/HGX554/HGX586/HGX167/HGX169/HGX661 为 HTTP 200、Reading=null。

**SMC 详细清单限制仍存在。** 默认 60 秒预算下，HGX478/HGX582/HGX061
超时。显式 --node-timeout 120 的独立复测各返回 81 行、84 GET，
耗时 61.038/54.375/77.104 秒。HGX462 默认预算已成功。
没有更改现场超时或将重试算成默认通过；并行尝试未解决全部超时，已撤回。
SMC 01.07.04.00 当前两种 BIOS 的 Thermal 各返回 36 行，较旧样本多出
MemberId=35，按实读数据更新对应 fixture 和精确读取记录，保留历史版本。

**介质状态修复及边界。** HGX260/HGX346 的 VMMService 持续 HTTP 500。
标准 VirtualMedia 集合存在但 Manager 未挂链接；槽位响应把
/VirtualMedia/CD 写成 /VirtualMediaCD，且 Inserted 为 null。
状态读取现查已验证的固定集合，校验完整成员及匹配 Id，仅允许这个缺斜杠
形式的 URI 别名，未知插入状态显示 NA，保留 OEM 服务不可用说明。
两台实机已返回两个槽位，插入状态为未知；服务恢复及挂载仍待验证。
挂载准备仍检查 OEM 服务，失败则零写入阻断。正常代表机的状态查询复测仍通过。

六组主资料各有 22 项适用只读回放和 opt 预览，补齐原有 MAC、启动项、
详细清单、GPU 清单、SMC BIOS 选项说明以及缺失的 2.03.ee、01.12.05.00
和独立 BIOS 2.0 布局。只合入本次命令已读取的必要响应，未重新爬全树。
快照支持显式本地 BIOS 说明路径及 Location.Uri；默认采集根集合不增加。
旧快照通过 previous_capture 的文件、提交和 SHA256 追溯，未覆盖的旧响应保留，
不把跨时间补充冒充一次性完整备份。事件正文与任务内容保留私有证据。

本次没有可用 B200、NVL 或 AMD 实机，未扩大这些范围的当前验收。
未做电源控制、风扇调速、BIOS 写入/激活、日志清除、介质挂载、
BMC 重置、固件升级、OS NUMA/虚拟化或性能测试；历史证据保持原范围。

<a id="wistron-gb300-20261216"></a>

### Wistron GB300 NVL · 2026-12-16 · d9b8b11

单柜只读 CLI 验收，按角色选取全范围，并发数等于该角色主机数。计算托盘 01–18，NVSwitch 01–09，电源架 01–08。参考版本为计算托盘 BMC 01.05.26.0305、NVOS 25.02.4347、电源架 PMC 3.1.6。请求统计 HTTP GET 发送次数或本地 SSH 启动次数。行数不含表头和错误。CPU 为主进程用户态与内核态之和，每次主进程峰值 RSS 均为 18 MiB，不含子进程。

| 命令 | 成功主机 | 数据行 | 请求 | 耗时秒 | CPU 秒 |
|---|---:|---:|---:|---:|---:|
| `nodefan check` | 18/18 | 288 | 18 | 1.28 | 0.20 |
| `nodepsu check` | 18/18 | 36 | 36 | 1.02 | 0.21 |
| `nodefru` | 18/18 | 36 | 54 | 4.65 | 0.21 |
| `nodemon --count 1` | 18/18 | 18 | 72 | 9.37 | 0.24 |
| `nodetemp` | 17/18 | 969 | 251 | 18.65 | 0.42 |
| `nodetemp` | 18/18 | 1026 | 254 | 15.36 | 0.44 |
| `nodetemp --no-cache` | 18/18 | 1026 | 344 | 12.91 | 0.49 |
| `nodetemp --no-cache` | 17/18 | 969 | 344 | 14.20 | 0.46 |
| `nodetemp --no-cache` | 18/18 | 1026 | 344 | 20.88 | 0.59 |
| `nvswhc --check version,health --details` | 9/9 | 9 | 9 SSH | 4.79 | 0.16 |
| `nvswpsu --details` | 9/9 | 9 | 9 SSH | 0.40 | 0.16 |
| `nvswtemp` | 9/9 | 72 | 9 SSH | 0.56 | 0.16 |
| `nvswuphy status` | 9/9 | 9 | 9 SSH | 42.51 | 0.16 |
| `psfan check` | 8/8 | 96 | 8 | 0.29 | 0.18 |
| `pspsu check` | 8/8 | 48 | 104 | 2.21 | 0.25 |
| `pstemp` | 8/8 | 264 | 8 | 0.48 | 0.18 |

同一命令按执行顺序列出，重试保持并发和节点时限不变。默认温度首轮一台 ThermalMetrics 不完整，禁用缓存第二轮一台失败，仅保留错误标记。两次均保留其他 17 台输出，后续同参复测均成功。未单独统计底层超时次数。

默认成功轮包含 180 次 ThermalMetrics 和 74 次 SSD 状态读取。每台 10 次汇总查询，按空值追加 4 或 6 次。禁用缓存成功轮另有 90 次身份查询。UPHY 默认时限读全 1,296 路。此前显式限制为 22 秒时各台均有未知项，52 秒复测读全。

归档 r2 沿用 12 月 14 日采集日期，补入已有独立快照的四条 SSD 响应及时间戳。previous_capture 逐级记录前版文件名、提交和 SHA256。


### nodemacs 默认输出修复（2026-12-16）

本次核查旧 HGX 的 Aivres、AMI、BYD、Compal、Dell、DGX、Gigabyte、Lenovo、Netweb、SMC 十个厂商目录。SMC 默认输出恢复接口编号、名称、描述、MAC、链路及速率；Aivres/KAYTUS 恢复全部端口记录、原字段、地址格式和管理接口。AMI、BYD、Compal、DGX、Gigabyte、Netweb 默认恢复原管理接口；Dell 恢复链路与速率。各 OEM 保存查询路径、字段和格式，按设备顺序返回。

只读核对七台既有代表节点，覆盖 SMC SYS-822GS-NB3RT 的三种 BMC 固件及两种 BIOS 布局、KAYTUS KR9288-X3 的两种 BMC 固件。SMC 每台 9 行，Aivres/KAYTUS 每台 18 行；以原始响应按旧脚本字段表达式逐项比对。六份对应机器快照定向补齐 MAC 响应，保留各资源时间和上一版提交及校验值。离线 CLI 回归核对完整输出及精确请求，SMC 为 11 次 GET，Aivres/KAYTUS 为 31 次 GET。本次未执行设备写入；其他 HGX 厂商使用旧源码与离线回归核对，未新增真机验收。

SMC SYS-822GS-NBRT B200 的两份已存快照仅覆盖传感器范围，缺少网卡接口，MAC 回放仍为资料缺口。Wistron 的两份温度异常局部快照也不具备 MAC 范围，使用对应完整机器快照验证。既有快照回放与新机型验收分别记录；本次不扩大真机检查范围。

2026-12-17 · Wistron GB300 的 nodemacs 按设备顺序读取 Redfish BootOptions 和 Manager EthernetInterfaces。未上报的 MAC 显示 NA，不访问主机操作系统。 两台实机共 20 行与原始响应逐项一致。BMC_0 返回 eth0、eth1、hostusb0。Redfish Boot000C 仅含 Intel I210-T1 名称。主机 UEFI 与 ethtool 核对了 0005:09:00.0 上 enP5p9s0 的永久地址，脱敏证据单独保存在机型清单。


SMC GB300 定位字段复核：现存快照已提供七个网络启动项的 MAC、位置标识、名称及完整 PCI/UEFI 路径；此前默认输出仅保留启动项编号和 MAC，属于代码丢字段。SMC OEM 已恢复这些字段，nodebootorder 同时显示实际启动顺序、名称和路径。2026-12-16 在两台托盘逐字段核对 7 条 OS、4 条 BMC（eth0、eth1、hmcusb0、hostusb0）和当前启动顺序。70.02.02.01 / BIOS 2.4b 快照已补齐清单 11 条 URI。单台通过 VPD 序列号和永久 MAC 核对 BF3 p0、p1 对应 0016:01:00.0、.1。CX8 只确认到 IO 板，同板两个控制器共享序列号。运行时不推断卡名。Dell XE9780 改为五列逗号分隔，UEFI 路径内的逗号按 CSV 规则加引号。


### 2026-12-17 SMC GB300 CX8

同板共享序列号。在一台托盘上，四个 PCI VPD V3 分别与四个 IRoT UUID 完整匹配。按 CX8 同编号固件项的 RelatedItem 确认控制器，核对 ContainedBy 和启动项 PCI 位置。另两台 BMC 的启动地址偏移一致，一台同固件未公开 IRoT。仅记录样本，运行时不推断。

| PCI BDF | Boot | NetworkAdapter |
|---|---|---|
| 0000:03:00.0 | Boot0002 | IO_Board_0_CX8_0 |
| 0002:03:00.0 | Boot0003 | IO_Board_0_CX8_1 |
| 0010:03:00.0 | Boot0005 | IO_Board_1_CX8_0 |
| 0012:03:00.0 | Boot0006 | IO_Board_1_CX8_1 |

### 2026-12-18 SMC HGX B200 读取问题修复

单台 SYS-822GS-NBRT，BMC 01.07.07.00、BIOS 1.5；基线 1e66a91 加本次工作区改动。
使用现有 inventory.ini 和默认单请求 10 秒、节点 30 秒预算，未重启主机或 BMC。
详细清单从串行超时改为四路并发，18.145 秒读全 42 个资源，42 GET 全为 200。
该项的 Chassis 集合用于确定实际成员；未删除或限制组件范围。

| 读取 | GET | 行数 |
| --- | --- | --- |
| 温度 / 进风 / 风扇 / PSU / 监控 | 1 / 1 / 1 / 8 / 3 | 44 / 1 / 5 / 6 / 5 |
| GPU / BMC 信息 / BMC 时间 / FRU | 2 / 1 / 1 / 1 | 8 / 4 / 1 / 1 |
| 主机 / BMC / HGX 日志 | 1 / 1 / 1 | 67 / 32 / 0（有效空集合） |
| MAC / PXE | 52 / 36 | 15 / 8 |

MAC 保留 Down、零地址和虚拟口，明确十二个物理口的机型、槽位和端口；
BF3 两口关联槽位 9，板载两口关联槽位 0，启动项 B/D/F 已保留。
八个 CX7 口的 PCI 地址及 PCI 域号未由这些接口提供，不能推断。
NVMe_SSDB 温度为 Absent/NA，未伪造读数；补查 HMC 后 GPU 总功耗约 1554 W。

此前同机风扇 auto/max 控制已实际生效并恢复原始 FullSpeed，温度和风扇健康为 OK。
新版活动样例补齐本次读取依赖，旧正常样例通过 previous_capture 追溯；
缺席风扇的异常样例保持独立。日志和任务正文仅留受限证据。
固件写入、本轮重启生效、电源控制及历史批量缺口未完成，不宣布整机认证。

补验：固件清单 81 行/7 GET；两个任务入口各 2 行/3 GET。活动范围快照含 139 条成功资源，22 项只读回放无依赖缺口。OS VPD 独立补齐 8 张 CX7、1 张 BF3 的完整 PCI 地址及 4 个物理以太网口永久 MAC。

QuietBoot 和 PXE 暂存恢复通过，862 项当前/待生效属性及两组启动顺序与基线一致。PXE 旧组名 PATCH 返回 400，按动态组名重规划后恢复成功。SOL 主机登录提示、退出和占用释放通过；OS boot ID 未变，风扇恢复原 FullSpeed。介质两次均以连接失败结束，三槽均未插入，临时 HTTP 文件已删除；槽位 1 测试 URL 未清空（Image 只读、EjectMedia 返回 404），精确恢复未完成。详见[机型说明](hardware/smc/hgx/sys-822gs-nbrt/README.md)。

### 2026-12-18 nodevm 回程诊断与 SMC B200 清理

在基线 46d73d7 上直接 Redfish 复验：修正临时 HTTP 回程后，两个槽位成功挂载并弹出，最终三个槽位为空；启动设置未变，临时策略已撤销。无主机/BMC 重启，主机光驱可见性未验证。后续新 diagnose CLI 的实机只读检查覆盖默认探测、实际来源/接口建议、空观察窗口：15 次 GET，零设备写入，路由规则未变。新 CLI 的抓包与实际 BMC 挂载组合未重做；既有脱敏包头做离线回放。IPv6、HTTPS 和其他厂商网络诊断仅有自动测试或待实机验证，不转移此机的验收结论。见[机型及证据](hardware/smc/hgx/sys-822gs-nbrt/README.md)和[排障指南](VIRTUAL-MEDIA-NETWORK.md)。

## Dell XE9780 · IPv4 PXE / HTTP · BIOS 1.10.5 · iDRAC 1.30.65.51

操作人员提供的重启前后回读显示，单台 XE9780 从一个板载 InfiniBand PXE 项变为四个 PXE 和四个 HTTP IPv4 项。Boot0002 已指向 Slot 6 端口 1 的 PXE，端口 2 的 PXE 为第六项 Boot0005。此记录仅验证启动项生成及顺序，未验证镜像加载或新建作业分支。 [Dell XE9780](DELL-XE9780.md)

## NVIDIA DGX B300 · 2026-12-23

DGX B300 的 `base --dry-run` 目标为关闭 PCT、关闭 VMX、开启 NUMA、关闭虚拟 NUMA。`opt --dry-run` 的 PCT 目标为开启。两者按 Redfish 值比较，出现差异时先在 Linux 核实，避免重复写入。

2026-12-23，40 台 DGX B300 通过 `--set` 暂存 `PctEnable=Disable` 和 `ProcessorVmxEnable=Disable`，重启后启动 ID 全部变化。160 个有 CPU 的功耗域中，`intel-speed-select perf-profile info` 均显示 SST-TF 和 SST-CP 关闭，`core-power info` 均显示 CLOS 关闭。所有节点均无 `vmx` 标志。Redfish 当前值与待生效值在 21 台上均为 Disable，在 19 台上均为 Enable。未验证再次重启后的持久性。

单台验证 SOL 连接和退出、电源状态、12 个 PSU 和 64 个非零风扇读数。40 台均识别 8 张 GPU，Fabric Manager 均为 active。

## NVIDIA DGX B300 · DGXB300 · BMC 01.01.44 · 2026-12-21

环境温度。nodeinlet 仅取 DGX Thermal 中名称为 TEMP_AMBIENT 的唯一有效 ReadingCelsius。成员编号会变化。缺失、重复或无效时不采用主板或 GPU 板进风温度。单机文本及 JSON 已验证。示例组 nvidia_dgx 指定 gpu=b300，读取 Thermal 一次。现场清单省略型号时先读取 Systems/DGX 确认机型，共两次 GET。

BIOS 01.00.08，Xeon 6776P。使用 `nodebios NODE base --dry-run` 或 `nodebios NODE opt --dry-run`。每次预览读取 Systems/DGX、Bios、Bios/SD、英文属性注册表，共 4 次 GET（不含适配器识别）。BASE 要求 VMX 关闭、NUMA 开启、虚拟 NUMA 关闭。OPT 继承 BASE，并对照现场的睿频、逻辑核、HWP、EPB、低延迟、C 状态、PCT、I/O、Uncore 和预取设置。依据为现场一致值及[CPU 调优指南](CPU-OPTIMIZATION.md)，未采用其他机型的 SPEC 参数。PCT 性能待测。

DGX B300（BIOS 01.00.08）没有可配置的 Redfish SNC 选项，SNC 标为不适用。单机 OS 实测双路 CPU、两个 NUMA 域，每路一个，符合拓扑目标。两套预览仅 VMX 不符。当前适配器仅支持预览，两个预设均不支持暂存。40 台只回放当前值，共用单机身份和注册表，未批量验证暂存、重启和生效。[脱敏样本](hardware/nvidia/hgx/dgx-b300/bios-preview.json)只保留身份、设置链接、目标值和相关注册表项，测试模拟 pending。

单台计算节点，BIOS 01.00.08，双路 Xeon 6776P，2048 GiB，8 个 B300 SXM6 AC。配置 oem=nvidia platform=hgx gpu=b300 时，Thermal 一次 GET 返回 64 条 RPM（机箱 40，电源 24）。PSU 展开集合及 12 个 Metrics 共 13 次 GET，原始 13 次请求仅提供输出瓦数，输入与模块健康未知。未配置 gpu 时各增加 5 次身份读取。温度 121 条有效，TEMP_MB_1G_LAN 为 Absent。监控使用机箱平均瓦数，GPU 功率缺失。主机 6 个接口（含 1 个虚拟接口）和管理器 2 个接口与 CLI 一致，12 个网络功能缺少 MAC，BF3 映射待核实。虚拟介质禁用，零槽位。未验证控制、串口及物理批量。回放缺口见清单。

[DGX B300](hardware/nvidia/hgx/dgx-b300/redfish-archives/manifests/compute/dgx-b300.json)

默认清单只读复测通过 BMC 信息与时间、FRU、GPU、BIOS 当前与 pending、网启列表。nodeinventory 一次返回 70 行，复测超时。nodefw show 超时。完整固件清单仍未通过，离线仅覆盖已采 BIOS 与管理器版本。

DGXB300 关机复测通过。仅在 Thermal 的 40 个机箱转子均为 Absent 且无读数、24 个 PSU 转子保留 RPM、Systems/DGX 确认 Off 时接受该布局。默认输出保留 40 个 NA 和 24 个转速，check 显示 Absent。开机正常路径不增加请求。[关机样本](hardware/nvidia/hgx/dgx-b300/read-exceptions/fan-off.json.gz)

DGXB300 电源复测（BMC 01.01.44）。原 13 次 GET 后增加 24 次逐槽传感器读取，现场清单另有 5 次身份读取，实测 6.335 秒，12 条综合状态 OK。IPMI 确认全部在位，冗余组健康 OK。模块原生健康和实机故障状态未验证。

DGXB300（01.01.44）电源读取优化。二级展开一次取得 12 组 Metrics，保留 24 次传感器和现场 5 次身份查询，总请求从 42 降至 30。交替测试原路径 4.89/5.73 秒，新路径 4.55/5.03 秒。另一次新路径耗时 8.25 秒。

### 2026-12-22 DGX B300 只读复测

BMC 01.01.44、BIOS 01.00.08。开机节点默认 nodeinventory 读取 70 项，耗时 9.52 秒。nodefw show 返回 73 行，包含主机 BIOS、BMC、HGX 管理器及 70 项组件，耗时 7.17 秒。关机节点同样返回 73 行，HGX 版本取自固件清单 HGX_FW_BMC_0，未实时访问断电的 HGX 管理器。仅该机型固件集合默认读取预算增至 20 秒，仍受节点总预算约束。按 DataSourceUri 核对成员，缺项、重复及未完成分页均报错。

nodemon 仅在主机开机时读取 HGX_Chassis_0_TotalGPU_Power_0。两台并发实测开机 1850 W、关机 NA。固件与 GPU 功率为同型号另一台开机节点补采，不能与原样本的机箱功率做同时刻比较。

开机节点 13 个适配器共 18 个网络功能，6 个 MAC 与主机接口逐项匹配（含虚拟接口），12 个未提供当前或永久 MAC。另有两个管理接口。沿 EthernetInterfaces → NetworkDeviceFunction → PCIeFunction 核实 15b3:a2dc（本机 pci.ids 标识 BlueField-3）。EthernetInterface1/2 对应 NIC4、00_53_00 功能 0/1，EthernetInterface3/4 对应 NIC9、00_CC_00 功能 0/1。映射仅适用于本次节点。

base 和 opt 只读预览均显示 VMX 开启。SNC 不适用，未列为配置差异。未写入、重启或验证性能。

2026-12-22 DGX B300（01.01.44）网络复测。默认 nodemacs 在开机节点返回 20 行。原 6 个主机接口（含虚拟接口）和 2 个管理接口保留原字段。另 12 个功能全部为 InfiniBand，其中 ConnectX-7 为 4 个，ConnectX-8 为 8 个。18 个功能经物理端口和 PCIe 链接定位，包含两张 BF3 的四个口。启动顺序 0007、0006、0004、0009、000A、000B 对应接口 3、1、0、2、4、虚拟 5。网络功能响应未提供 IB GUID，未查询 OS。其他固件和整批节点未验证。

默认 CLI 与同次 Redfish 响应逐端口对照通过。开机节点 10.87 秒，关机节点 8.44 秒，均返回 20 行。旧版无功能链接的接口布局保留原输出。

当前 DGX B300 默认以太网查询取代上述 20 行版本。两台实机各返回 6 条主机接口（含虚拟接口）和 2 条管理接口，原始字段和顺序逐项匹配。关机节点 1.06 秒，开机节点 1.70 秒。现场清单下有 5 次身份查询、2 次 EthernetInterfaces 查询，无 IB 或 PCIe 请求。

### DGX B300 虚拟介质 · 2026-12-22

开机单机，BMC 01.01.44。初始 Disabled、零槽位。启用后 CD1 至 CD4 均空。第一次挂载任务 6 以 InsertMediaError 408 失败，未确认唯一原因。任务 7 挂载成功，固件回写的 //host:0/path 导致原 URL 比较失败。任务 8 完成时共用轮询预算耗尽，命令误报失败。两次均按测试 URL 弹出并恢复禁用。

修正后使用默认超时，mount 从禁用状态自动启用并以 NFS Stream 挂载不可启动的测试 ISO，耗时 23.75 秒。任务 9 第十次读取为 Completed。CD1 的 Inserted 和 WriteProtected 均为 true，ConnectedVia 为 URI，完整 URL 匹配。CD2 至 CD4 为空。eject 后四槽均为 inserted=False、无镜像。stop 后 Disabled、零槽位。临时 NFS 导出已撤销，节点保持开机，未修改启动顺序。未验证 OS 内介质识别、从 ISO 引导、HTTPS、CIFS、其他固件或批量操作。

## Supermicro SYS-822GS-NB3RT BIOS Setup（2026-12-29）

BIOS 2.0，BMC 01.07.04.00。Redfish `Once/BiosSetup/UEFI` 回读 IPMI `a0 18`，重启后进入内置 EFI Shell（BootCurrent 0001）。IPMI `chassis bootdev bios` 回读 `80 18`，Redfish 显示 `Legacy`。电源循环后第 274 秒，SOL 显示 Aptio Setup 主菜单。Redfish Legacy 写入路径仅做离线验证。
