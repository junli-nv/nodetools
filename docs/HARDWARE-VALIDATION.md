# 历史实机验证记录

[文档索引](README.md) · [当前开发指南](DEVELOPMENT.md)

这里保留原实测机型、固件、覆盖、失败和缺口，不代表当前版本已在所有设备重新实测。精确请求认证见 certified-reads.json，原始资料见 hardware/MANIFEST.json；产品归属见 [NVL 历史验证范围](NVL-VALIDATION.md)。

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

计算托盘 inventory 配置 platform=nvl、oem=wistron、generation=gb300 后，默认主系统使用 Systems/system。显式 system_id 仍优先。MAC 正常路径只需 1 次 GET、7 条 PXE IPv4 记录。展开不可用时只回退到同一系统的 BootOptions 集合。

| 设备与 BMC 固件 | 命令 | GET / NVOS 查询 | 读数 |
| --- | --- | ---: | ---: |
| Wistron GB300 Bianca PDB 01.05.26.0305 | nodefan / nodepsu / nodeinlet / nodemon | 1 / 2 / 1 / 4 | 16 / 2 / 1 / 4 |
| Delta NVIDIA_PMC 3.1.6 | psfan / pspsu | 1 / 13 | 12 / 6 |
| NVIDIA N5500_LD 88.0002.1961 | nvswpsu / nvswtemp | 1 / 1（NVOS） | 1 / 8 |

nodepsu 默认输出两路 HSC 输入功率；--details 保留完整的功率、电流、电压和温度遥测。Delta 的 13 次请求包含集合、六个 PSU 详情和六个 Metrics。

| 设备 | 新增直读验收项 | GET | 输出 |
| --- | --- | ---: | --- |
| Wistron GB300 | `nodetemp` | 10 | 57 个温度位置，含 BMC 返回的 4 个 SSD 空值 |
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
（`platform=hgx`、`generation=b300`、`oem=smc` 或 `oem=aivres`）。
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
