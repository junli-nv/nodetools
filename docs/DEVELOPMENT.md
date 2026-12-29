# 开发者文档

[文档索引](README.md) · [English](DEVELOPMENT.en.md)

本指南说明当前实现与扩展方法；[标准正文](BMC-ADAPTATION-STANDARD.md)集中定义要求，[AGENTS.md](../AGENTS.md)规定代理执行检查，[检查表](NEW-MODEL-CHECKLIST.md)对应执行项。已有实测结果放在[历史验证记录](HARDWARE-VALIDATION.md)，不与长期规则混排。仅在任务要求报告时使用核查模板。

> **认证硬门槛：无对应实机样例，不得宣布验收完成。**
> 平台核查首先检查样例。每个新增认证或重新验收的厂商、角色、平台、
> 代际、BMC 实报型号、固件及实际布局组合，均须留存可复核证据。
> 脱敏归档、型号清单、总索引、SHA256SUMS 与可执行回放须随验收改动提交推送；
> 来源节点、采集时间、代码提交及原始证据保存在受限记录中。
> IPMI、NVOS 和写操作须有独立证据，Redfish 快照不能替代。
> missing_archives / replay_gaps 记录待完成项。认证须具备匹配平台的完整范围证据；
> 已有代码及允许缺口的测试结果分别作为实现和回归记录保存。禁止借用其他平台样例。
> 补采、脱敏核查、校验和及回放通过后才能关闭缺口。


本文说明 nodetools 的设计思路、模块职责、扩展方式和验证方法，供后续继续开发。

目录/适配器采用稳定产品型号；原始上报身份及 BIOS/BMC 版本分别记录，见 [MODEL-01](BMC-ADAPTATION-STANDARD.md#MODEL-01)。

## 文档写作要求

- 结论先行，随后说明适用条件、操作要求、验证结果及待完成项。
- 使用专业、客观、直接的技术语言。避免双重否定、反问、口语化表达、对话式辩解及重复解释。
- 直接写明支持范围、限制和处理方式。验证状态使用“已验证”“待验证”“不支持”等明确表述，并注明机型、固件、能力和证据范围。
- 实现、离线回归、实机读取、写入生效和性能分别记录。事实、推测及待确认事项须明确区分，中英文保持一致。

### README 的内容范围

README 仅维护项目用途、安装与最小配置、常用查询和文档入口。命令参数与完整流程归入命令参考，实现和机型适配细节归入开发指南，支持范围归入支持目录，实测结果及历史结论归入验证记录。仅在项目用途或快速上手流程变化时更新中英文 README；其他变更更新相应专题文档。

## 1. 背景与目标

早期 GB200/GB300 管理脚本按 OEM 分别维护，例如 `nodefan.*`、`nodepsu.*`、
`nodemon.*` 和 `pspower.*`，同类功能存在多份实现。
nodetools 提供统一的命令族，传感器与角色状态命令沿用既有的前缀命名约定：

- 传感器和角色状态命令名 = 前缀 + 对象：**前缀定角色**，**对象定主体**；
  - `node*` → compute tray，`nvsw*` → NVSwitch，`ps*` → power shelf；
  - 对象：`fan` / `psu` / `temp`（传感器）与 `power` / `eventlog` / `inventory`（信息）；
  - 例：`nodepsu`、`pspsu`、`nodepower`、`nvswinventory`。GBXX 三个前缀都要；BXX 只用 `node*`。
- 读取路径做成 **回退阶梯**，一套实现覆盖所有 ODM；
- 设备、凭据、角色、ODM 都从 inventory + 运行时探测得到，不再写死在脚本里。

已实现三组对象：**fan / psu / temp**（按角色适用，NVSwitch 无 fan 命令）、
**power / eventlog / inventory**（信息，三种角色各一套）与
**boot / bootorder / netboot / macs / bios**（启动，仅 compute），结构预留了继续加
对象。通用 BMC/FRU/任务/固件查询、nodeconsole、nodeos 及 IB/SPX 交换机入口已实现，具体范围见[命令参考](COMMANDS.md)；不按上述传感器前缀推断全部管理入口的角色范围。

> 命令本身输出固定英文；文档才分中英双语。

### 接口知识的来源

各 OEM 的 Redfish 端点、控制命令及传感器名称依据既有脚本整理：

- 顶层 `nodefan/nodepsu/nodesensors/nodemon`、`func.sh`（GB200 常量）、`passwd.sh`；
- powershelf / NVSwitch：`psmon`、`pspsu`、`pspower`、`nvswmon`；
- 各 OEM 模板：`oem/{ami,byd,dell,dgx,gb200,gigabyte,lenovo,smc}/`；
- GB300 变体（Wistron/Gigabyte/SMC/Inventec 的 sensor 名与逐 sensor 路由）：
  `nodefan.Wistron`、`nodemon.Wistron`、`nodemon.v2.Wistron`、`nodemon.ipmi.Wistron`、
  `pspower.Wistron`。

> 修改接口前，须结合对应脚本和响应样本确认字段语义。

## 命令派发

命令名由 **前缀（角色）+ 对象** 组成。传感器命令由 `arguments.SENSOR_COMMANDS`
（`config.ROLE_PREFIXES` × `SUBJECTS`）生成；信息命令由 `arguments.INFO_COMMANDS`
（`config.INFO_SUBJECTS` 给出的 对象→支持角色表 × `ROLE_PREFIXES`）生成，因此
某个对象只在部分角色出现时也能自然表达。两种调用等价：

```sh
./nodefan cp[01-18]           # argv[0] 即命令名，main() 按 basename 直接派发
nodetools nodefan cp[01-18]   # 或作为子命令
```

`nodelist`/`nodeping` 不分角色、覆盖整个 inventory（`list`/`ping` 是别名）。
其中**只有 `nodelist` 无需参数**：不带参数即默认列出全部，且以 0 退出。其余命令
（含 `nodeping`）都需要参数，**不带任何参数**运行（`len(argv)==1`）时 `main()`
打印该命令的完整帮助并以 **0** 退出——这是"给帮助"，不是报错（帮助文本打到
stdout，stderr 为空），也不回退查询整组。角色命令用 `commands.context._role_hosts` 解析：点名了
noderange 则在解析后再按角色过滤（跨角色的主机被跳过并提示）；改用
`--all`/`--group` 时取该角色分组。

## 2. 架构总览

```
nodetools (入口)
  └─ nodetools_runtime.cli
       ├─ arguments.py   解析参数
       ├─ inventory.py   解析/生成 inventory
       ├─ Inventory.select   选择器 → 主机列表
       ├─ reach.py       BMC ICMP 可达性检查（list/ping 命令用）
       ├─ scan.py        Redfish 端点扫描 + 缓存（唯一的缓存写入者）
       ├─ console.py      nodeconsole：IPMI SOL（legacy 端口 + pty 交互会话）
       ├─ runtime.py     并行引擎：建 Device、跑能力/控制（只读缓存）
       │    ├─ model.py       角色/ODM 读取（odm_for）+ 分类（classify）
       │    ├─ caps/*.py      传感器收集器（回退阶梯）
       │    ├─ subjects/*.py  信息对象（power/eventlog/inventory，逐行输出）
       │    ├─ oem/vendors/<vendor>/generic|hgx|nvl/*       ODM 差异（附加路径 + 控制动作 + 信息覆盖）
       │    └─ transport/*.py Redfish / IPMI / SSH 基础传输
       └─ report.py      输出格式化（传感器 CSV/汇总 + 信息逐行）
```

AMI MegaRAC 是 BMC 固件方案适配，位于 `oem/vendors/ami/hgx/__init__.py`，不是独立通信协议，不另设 `protocols` 目录。Redfish、IPMI、SSH 的通信实现在 `transport/`。AMI 回退不代表已确认整机厂商，也不自动扩大机型支持范围。

一次调用的数据流：

```
argv
 → Inventory.from_file(inventory.ini)         # 分组 + 变量 + 默认值
 → selection.select(...)                       # 名字/组/模式 → Host[]
 → Runner.run(hosts) / InfoRunner.run(hosts)  (ThreadPoolExecutor)
     每台: 解析角色凭据 → 建 Redfish+Ipmi → Device（附 scan profile，若无缓存则为 None）
           ├─ 传感器 --action: 读 profile 的 ODM → oem.get(odm).fan_control
           ├─ 传感器否则: caps.collector_for(cap)(device) → readings[]
           └─ 信息命令: compute 读 profile 的 ODM → subjects.handler_for(subject)(device, action)
 → report.render(results)                      # 传感器 行/汇总；信息 原样逐行
```

## 3. 模块职责

| 文件 | 职责 | 备注 |
| --- | --- | --- |
| `config.py` | 常量：对象名、默认 jobs/timeout、缓存目录、角色↔分组、命令前缀↔角色、默认 chassis | 调参入口 |
| `errors.py` | 异常层级 | `CapUnsupported` 表示"该 ODM 不支持此动作" |
| `core/hostlist.py` | 主机名范围展开 | 见第 5 节，带单测 |
| `core/inventory.py` | inventory 解析 + `hosts.list` 生成器 | 语法见第 5 节 |
| `Inventory.select` | 选择器解析（组/名字/模式） | 只选你点名的机器，不做关联 |
| `core/reach.py` | BMC 的 ICMP 可达性检查 | `list`/`ping` 命令用；不涉及凭据 |
| `core/scan.py` | 探测各集合端点，记录每个 chassis 的能力图 + 设备身份/ODM | **唯一的缓存写入者**；其余命令经 `rung_chassis`/`odm_for` 读 |
| `core/model.py` | `Device`、`platform_for`、`odm_for` | 根据 BMC 身份和库存覆盖分类 |
| `transport/redfish.py` | Redfish `get/get_raw/post/patch` | `verify=False`，连接超时 3s |
| `transport/ipmi.py` | ipmitool 封装，`sdr` / `raw` | 双模式传密码，见第 5 节 |
| `oem/vendors/dell/hgx/racadm.py` | Dell racadm | 不可用时 `available()` 返回 False |
| `caps/common.py` | Reading 构造、health/speed/num、集合/传感器枚举、`rung_chassis` | 共享工具 |
| `caps/{fan,psu,temp}.py` | 三个传感器能力的回退阶梯 | 见第 4 节 |
| `subjects/common.py` | 信息对象工具：`resource`/`entries`/`log_lines`/`column_t`/`jq`/`post`/`patch` | 逐行输出的共享工具 |
| `subjects/{power,eventlog,inventory}.py` | 三个信息对象的 handler；nvsw 转 ODM 的 `nvswitch_power`、ps 走固定 NVIDIA 路径、compute 转 ODM | 见第 4b 节 |
| `subjects/{boot,bootorder,netboot,macs,bios}.py` | 五个启动对象的 handler（仅 compute），转 `device.odm.<subject>` | 见第 4c 节 |
| `commands/console.py` | `nodeconsole`：`_argv`/`open_one`/`close_all`/`attach`（IPMI SOL，legacy 端口 + pty 交互） | 见第 4d 节 |
| `oem/base.py` | 共享 IPMI、Redfish、启动和格式化方法 | 未实现的厂商操作抛出 `CapUnsupported` |
| `oem/vendors/<vendor>/generic|hgx|nvl/<model>.py` | 单个 ODM 的控制动作/专用 chassis/信息覆盖 | 读数据主要靠通用阶梯 |
| `core/runtime.py` | `build_device`（附 scan profile）、`Runner`/`InfoRunner` 并行、`Scanner`、错误隔离 | 每台独立 try/except |
| `core/report.py` | 传感器行/汇总（按对象选字段顺序）+ 信息逐行（`format_lines`） | 兼容 `grep -v ,OK` |

### 厂商工具

厂商工具的安装脚本、依赖检查和调用代码放在使用它的平台目录。RACADM 归 Dell HGX，OneCLI 归 Lenovo HGX。NVL 不继承 HGX 控制能力。离线测试须覆盖缺少依赖、只调用一次、失败和超时。

## 4. 收集阶梯（回退顺序）

每个能力都是"依次尝试，返回第一个有数据的后端"，用 `caps.common.first` 实现。
回退必须限定在本能力范围，校验资源身份和完整结果，不能仅凭非空响应接受数据。

- **fan**：`ThermalSubsystem/Fans`（逐成员取 `.SpeedPercent.SpeedRPM|Reading`）
  → `Thermal.Fans[].Reading` → `Sensors`（名字含 `fan`）→ IPMI `sdr type Fan`。
- **psu**：`PowerSubsystem/PowerSupplies`（取值 `PowerMetrics.InputWatts` 等；
  powershelf 状态取 `Oem.deltaenergysystems.Power` → `On/Off`）
  → (powershelf) Delta `Oem/deltaenergysystems/AllSensors`
  → `Sensors`（名字含 `psu/hsc/pwr`）→ IPMI `sdr type Power Supply`。
- **temp**：`Thermal.Temperatures` → `ThermalSubsystem/ThermalMetrics`
  → `TelemetryService/MetricReports`（按名字过滤 temp 关键词）
  → `Sensors`（名字/`ReadingType` 含 temp）→ IPMI `sdr type Temperature`。

每个阶梯函数都遍历 `chassis_list(device, DEFAULT_CHASSIS)`，即"探测到的 chassis +
`config.DEFAULT_CHASSIS`"，因此 `Chassis_0` / `1` / `System.Embedded.1` /
`DGX` / `PDB_0` / `PowerShelf_0` 都能命中。若存在 scan 缓存，则改走
`rung_chassis(device, key)`：只遍历"该阶梯的 key 在缓存里为非空/存在"的 chassis，
并在缓存表明该端点整体缺失时短路，避免无谓探测（见第 5 节"扫描缓存"）。

**Reading 统一结构**：`{id, name, value, health}`。health 取
`.Status.Health or .Status.State or "Unknown"`；powershelf 特判为 `On/Off`。

## 4b. 信息对象（power / eventlog / inventory）

信息对象是**逐行输出**的：handler 返回一串**完整输出行**（已带 `<node>: `，
eventlog 的 BMC/HMC 带 `[BMC]`/`[HMC]` 前缀），`report.render` 检测到结果里有
`lines` 就原样打印，不再走 CSV/汇总模型（见 `report.format_lines`）。这样做的目的是
与旧脚本逐字对齐，`grep -v ,OK`、`awk -F:` 之类既有管道不受影响。

派发规则（`subjects/{power,eventlog,inventory}.py`）：

- `runtime.InfoRunner` 按平台、产品归属、组件 OEM、设备角色、代际和具体机型选择适配器。
- `Oem` 提供普通 IPMI 电源操作与协议辅助方法。未知设备不继承 NVIDIA 日志清除、交换机或电源架复位、GB BIOS 格式和 AMI 虚拟介质。
- `vendors/nvidia/nvl/tray.py` 由 NVIDIA、Inventec、Wistron 显式复用，提供 GB 计算托盘日志、MAC 和 BIOS 方法。旧基础设施固定路径仅由 NVIDIA 参考适配器使用。显式资源选择和产品角色分派独立处理。Compal NVSwitch 可发现 `Systems/Self`，未启用 `FullPowerCycle` 回退。
- 适配器显式选择 AMI 虚拟介质实现。Lenovo GB300 复用空集合状态格式化。标准 Health 缺失时，各机型的 Delta 电源架实现自行解析电源状态。
- 未支持动作须验证零写入。NVIDIA AUX 必须确认动作地址和允许值，禁止预先关机或猜测 Raw。各厂商分别核验 reseat、BF3 属性和目标。迁移前后比较请求、命令参数、输出与错误。

改信息对象前，**先回读对应旧脚本**确认端点、字段与分隔符（空格 / 逗号 / tab /
`column -t` 对齐），不要凭字段名猜。`subjects/common.py` 的 `column_t` 近似
`column -t`，`jq`/`jq_out` 近似 `jq`（注意 `jq -r` 与 `jq` 的引号差异，见 SMC/NVSwitch
的 `PowerState` 带引号）。

## 4c. 启动对象（boot / bootorder / netboot / macs / bios）

这些对象仅面向 compute，通过适配器接口派发；专用端点和响应语义由厂商实现。

- `nodeboot`：一次性覆盖，默认 IPMI；显式 Redfish 校验所选 System 和支持目标。
- `nodebootorder`：持久顺序和启动项名称/路径，pending 与一次性覆盖分别处理。
- `nodemacs`：完整查询网卡与端口 MAC，保留厂商字段、默认范围和设备返回顺序；执行 [CAP-MAC](BMC-ADAPTATION-STANDARD.md#CAP-MAC)。
- `nodebios`：查询 active/pending；set/base/opt 独立控制，校验能力/注册表、暂存并完整回读。
- `nodenetboot`：默认只读列 PXE；prefer 整批预检、检查冲突并回读。通用 Plan 声明读取/请求/描述/比较，SMC/Aivres 在厂商目录实现计划。
- `nodevm`：status 只读，每次 mount/insert 先完成厂商 vm_prepare，确认服务生效和槽位可用。enable/mount/eject 是写操作，响应不明时不盲目重试。

通用 Redfish 传输支持请求头，须保留 ETag 等必要条件。完整流程见 BIOS 和 RemoteMedia 准备检查章节。

## 4d. 控制台（nodeconsole）

计算节点必验 CAP-CONSOLE。至少用一种获准的后端看到真实主机串口提示或输出，按 Ctrl-] 退出并确认会话已释放。仅登录 BMC 不算通过。在空闲端口使用 `nodeconsole HOST open --console --no-log --no-reconnect`，该模式不预先断开会话。旧版 IPMI open 可能断开他人连接。IPMI 和 SSH 日志不直接记录键盘输入，远端回显仍可能包含敏感信息。

`nodeconsole --ssh` 用 OpenSSH 连接 BMC 上的串口入口，并沿用单节点和 pty 会话规则。

`nodeconsole` 不在 `SENSOR_COMMANDS`/`INFO_COMMANDS` 里，而是 `arguments` 里的独立
子命令，由 `commands.operations._cmd_console` 直接处理（在 info 命令检查之前派发）。`console.py`
只依赖 `transport` 与 `runtime`（不碰 sensors/subjects），分两条路径：

- **legacy 端口**（默认）：`open` 先 `sol deactivate`（cipher 17）再
  `sol activate usesolkeepalive`（cipher 17，`-N 5 -R 5`），**继承终端 stdio**直接接管，
  多选时只用第一个节点；`close` 对所选节点用 `ThreadPoolExecutor(jobs)` 并行
  `sol deactivate`（无 cipher、无 `-N/-R`），合并 stdout+stderr 后逐行打印
  `<node>: <line>`，空行跳过（对应旧脚本 `xargs -I {} printf`）。`_argv` 构造
  `ipmitool -I lanplus -H ... -U/-P`（`--ipmi-env` 时 `-E` + `IPMI_PASSWORD` 环境变量）。
- **`--console`/`--interactive`**：`attach` 用 `pty.fork()`+`execvpe` 起一个可交互
  SOL，记录 JSON Lines（`_Log`，默认 `logs/sol_<label>_<stamp>.jsonl`，0600），
  `_relay` 做裸终端中继并把 `Ctrl-]`（`\x1d`）当本地断开；断开后按
  `--reconnect-attempts`/`--reconnect-delay` 重连（`--console` 默认开启重连）。
  要求恰好一个节点且 stdin/stdout 都是 TTY，否则 rc 2。`_reap` 负责发送 `~.`
  退出码并回收子进程。

> 与旧脚本的偏差：旧 `nodeconsole` 无参 `exit 1`，框架约定无参打印用法并
> `rc 0`（与其它命令一致）。

## 5. 关键约定

### 开发原则（务必遵守）

- **注释用 `#`**：`inventory.ini`（及其模板/生成器）沿用 `#` 注释，与旧
  `hosts.list`/INI 习惯一致。整行以 `#`（或 `;`）开头、或行内出现 `#` 之后的内容
  一律忽略；解析与生成都要遵守，任何后续新增的清单/配置文件也照此处理。
  不要用 `//`、`--` 或其它风格另起一套。
- **必须并行**：所有"逐节点"操作（fan/psu/temp/控制/`ping`…）跨节点必须并行，
  等价于旧脚本里的 `xargs -P`（默认 `jobs=18`），**不得串行**逐台执行。
  单节点内部按阶梯顺序回退属于正常（一个节点的多后端探测本身就是有序的），
  但节点之间不能排队。实现一律走 `runtime.py` 的 `ThreadPoolExecutor(max_workers=jobs)`。
- **hostlist 双向往返**：既要 SLURM 风格**展开**（`expand`，喂给操作），
  也要 SLURM 风格**合并**（`compact`，`list` 默认输出），且 `expand(compact(x)) == x`。

### BMC 机型适配规范

规范正文以 [BMC 机型接入与适配标准 v1.7](BMC-ADAPTATION-STANDARD.md) 为准，覆盖新增机型、已有实现整理、公共优化及固件复核。每次按条目使用 [检查表](NEW-MODEL-CHECKLIST.md) 和 [空白模板](templates/new-model-onboarding.md)。实现、自动回归、只读/控制实机及物理批量分别验收；默认核查只读，电源默认仅查状态。厂商实现细节保留在本指南和代码中，不重复维护另一套门槛。

后续新增、整改与重构必须遵循厂商优先组织及[整改计划](BMC-ADAPTATION-PLAN.md)：NVL 按 GB200/GB300 展开三个角色，迁移前后核对覆盖、兼容和全部已有样本回归。

### 已保存 Redfish 样本的用途与验证顺序

各厂商同一平台、代际、角色、机型和固件的每种已确认正常布局默认只保留一份标准快照。
选择组件健康、资源完整、响应稳定的代表设备。只有核实硬件或接口确有差异时才增加布局。
替换前对照原样本检查端点覆盖、请求数与读数，完成脱敏、校验和离线回放。
异常缺失用测试在内存中模拟，旧样本通过 Git 历史追溯。

保存样本是为了离线复现已验证机型、开发适配器和防止公共修改造成回归。
新增/整改适配和公共逻辑变更时，先检查已归档的匹配型号、角色、固件与布局，
优先使用现有样本经过真实 Runner/CLI 严格回放，核对精确请求、完整读数、
分页、异常与回退，再为缺失范围补采；不要求所有机型或每台机器重复上实机。
开发说明是验证规则，保存的响应/写入记录及其回放才是对应行为证据。
只读快照不证明真实写入效果；已有写操作记录可回放协议处理，
实际控制、生效或物理规模缺少证据时保持未验证。
旧快照/不同固件可用于兼容回归，但不能扩大其型号、固件、能力或后端认证范围。
每次变更报告使用哪些样本/能力回放、哪些通过，以及尚缺哪些样本或实机验证。

### 已确认的目录与变更约束

遵循标准 [ARCH-01](BMC-ADAPTATION-STANDARD.md#ARCH-01)、[LAYER-01](BMC-ADAPTATION-STANDARD.md#LAYER-01)、[DATA-01](BMC-ADAPTATION-STANDARD.md#DATA-01) 和 [INVENTORY-01](BMC-ADAPTATION-STANDARD.md#INVENTORY-01)。目录及变更治理规则只在标准正文维护；整改计划跟踪落实工作，历史阶段结果不作为现行要求。

### 公共框架与厂商适配

#### OEM 代码归属与配置原则

[架构整改记录](history/REFACTOR-PLAN.md)记录迁移状态。以下为新增和迁移代码的设计原则，现有路径与配置在迁移前继续有效。

- 公共层负责命令、选择、并发、超时、输出、凭据和协议原语。厂商负责端点、字段解释、控制流程及限制。允许局部重复，只有稳定且实际共用的行为才上移。
- Generic、HGX、NVL 统一使用 `vendors/<vendor>/<platform>/` 包目录，以 `__init__.py` 作为模块入口。各厂商按实际支持的平台建立目录。简单实现可保存在入口文件，功能增加时在同一目录内按职责拆分。HGX 按厂商和功能维护。具体型号按需覆盖或禁用单项功能，显式禁用后不得回退。GPU 代际变化本身无需复制整套实现。Dell RACADM 的依赖检查、安装说明和调用归入 dell/hgx/，NVL 不依赖它。
- NVL 按整机厂商、机型、角色组织，如 smc/nvl/gb300/powershelf.py。GB200 和 GB300 分别维护 Compute Tray、NVSwitch 和 PowerShelf。组件供应商在机型内处理，禁止仅凭代际猜测。
- 公共层只承载跨厂商稳定的行为。提取前要确认各实现的语义、失败处理和变更原因一致。无法确认时保留在各自的厂商和机型目录。不同 OEM 或同一 OEM 不同机型的 PowerShelf 可以重复实现，确保修改一款机型不会影响其他机型。
- Generic 与 HGX 按厂商和平台直接选择实现，默认 compute。同组可以有多种型号。通用操作不预查服务器、CPU 或 GPU 身份，不新增身份缓存或批量发现命令。用空缓存的请求序列验证没有多余探测。
- BIOS 优先复用本次读取的属性，核对语义、可写性、允许值及依赖，跳过已符合项。仅在操作需要时补查必要信息。保留专用预设和危险操作的身份与适用范围检查。
- 一份 `inventory.example.ini` 同时展示 Generic、HGX 和 NVL 多厂商分组。NVL 使用 `platform=nvl gpu=gb200` 或 `platform=nvl gpu=gb300` 加 `role`。分组名无需包含代际。验证完整示例与单厂商裁剪后的分派。
- 迁移后每台设备必须有 `oem` 和 `platform`，允许全局或分组继承。移除 inventory 字段 `generation` 和 `product_vendor`，不保留别名。`oem` 表示整机厂商。
- 导入必须指定 `--oem` 和 `--platform`。按厂商和平台分批使用三列 hosts.list，校验标签、厂商和角色冲突。只读取 passwd.sh 四项赋值，不执行脚本、不访问 BMC。保留人工设置，重复导入不增加记录。
- PowerShelf 按整机厂商、机型和角色直达认证实现，正常查询不额外识别供应商。记录组件型号、供应商、固件和接口。证据不足时禁止专用控制。
- BMC 管理角色须提供 Redfish 两项凭据，计算节点另须显式提供 IPMI 两项；NVSwitch 和电源架可省略整对 IPMI 字段，填写时须成对。NVOS 使用独立 OS 凭据。单机优先于分组，分组优先于全局；不保留 `bmc_user` 库存别名。
- 复用代码不转移认证。按机型、角色、固件和能力核对证据。身份冲突或动作不支持时拒绝写入。变更公共逻辑须验证其他厂商和代际，避免给已验证的读取增加无关发现请求。

#### 已验证旧实现的迁移

用户确认旧实现已经过实机验证时，以该实现作为迁移基线。记录原文件及 SHA256，
逐项对照动作、端点、参数、顺序、输出和副作用，用独立基线测试、CLI 回归及已有快照完成迁移验收。
保留既有实测结论；本次未执行的真机操作单独说明。迁移完成与新增机型、固件或控制能力认证分别记录。
设备不可用时，按已确认基线完成代码迁移，不将重复真机复现作为交付前提。
与现行规范冲突的旧接口、隐式重启和现场凭据，按既定接口迁移并明确记录差异。

HGX、NVL 风扇参数和步骤归各 OEM 的 `fan_control_profile()` 或 `fan_control()`。
预览和执行使用同一配置，公共层保留接口、传输和预算执行。新增的账号、完整遥测、
BF3 预览和日志动作同样通过适配器扩展；公共派发不解释厂商字段。
本次逐文件范围、保留行为和回归入口见[旧功能对照](OEM-CROSSWALK.md#hgx-current)。


各 OEM 实现默认 `nodemacs` 查询及厂商格式，内部可用 `bmc_macs()` 组织管理接口读取。一次默认调用保留旧脚本已有的主机和 BMC 记录。保留显式资源选择及 `--no-cache` 语义。Gigabyte 的 Manager→风扇机箱规则位于自己的
`fan.py`，公共风扇层通过 `fan_read(device)` 调用。`monitor_power_fallback(device)` 在
厂商首选 Redfish 功耗缺失后、通用发现前调用；Gigabyte 自己负责 SYS_POWER 命令、
单位、数值校验及资源范围限制。其他厂商未声明这些接口时保持原有读取。

#### 当前实现

按标准 v1.7 的 LAYER-01、DATA-01、INVENTORY-01 执行：共用层不放厂商实现，powershelf 按机型独立；资料统一到 docs/hardware/，库存示例只有 inventory.example.ini。


- **公共层定义兼容性契约。** 命令派发、适配器基类、共享传输和数据模型构成框架。
  已有的参数和默认值、适配器入参与返回值、输出结构、错误和回退语义都属于契约。
  新增厂商或机型时，沿用这些接口与规范。
- **厂商差异放在适配器。** 通过现有扩展点处理厂商专用端点、字段映射、固件差异和能力判断。
  按平台、OEM、角色和代际注册适配器，并让实现遵循公共契约。
  例如，Lenovo GB300 从 `BootOptions` 补充 `nodebootorder` 名称和路径的逻辑
  放在 `oem/vendors/lenovo/nvl/gb300/compute_tray.py`，影响范围限于该适配器。
- **公共接口变更须说明理由并验证兼容性。** 先说明现有扩展点为何不足，列出受影响的
  调用方、适配器和外部行为。规范取代旧行为时，说明迁移方式，不为兼容旧行为增加选项。
  除验证目标机型外，还要为受影响的现有实现补充或运行回归测试，按第 7 节做代表性实机验证，
  并记录缺少实机的组合。单一厂商的验证结果只覆盖该厂商的被测机型。
- **按 [LAYER-01](BMC-ADAPTATION-STANDARD.md#LAYER-01) 检查改动范围。** 先查机型实现，再查厂商适配器，最后考虑公共层。
  改动公共流程时，对比其他机型和厂商的请求目标、次数、重试与回退。对本应拒绝的操作，验证在原步骤停止且没有写入。
  例如，新增某机型的双 BMC 识别时，检查其他厂商原本在 Managers 阶段拒绝的请求是否仍在此停止，避免额外枚举 Systems。

### inventory 语法与优先级

每台 BMC 设备都要指定整机厂商 `oem` 和 `platform`。平台可选 `generic`、`hgx`、`nvl`。Generic 和 HGX 默认 compute。NVL 须指定 `role=compute`、`role=nvswitch` 或 `role=powershelf`。组名和主机名自定。单机设置优先于组设置，组设置优先于 `[all:vars]`。

建议填写可选字段 `gpu`，例如 `b300`、`l20`、`rtx` 或自定义名称。`platform` 单独决定架构。按 `oem + platform + gpu` 匹配登记的实现，未匹配时走该架构的通用路径。Dell XE9780 使用 `oem=dell`、`platform=hgx`、`gpu=b300`。导入时可传 `--gpu b300`。不要在清单中填写 `system_model`、`generation` 或 `product_vendor`。

**HGX 机型差异处理。** `oem` 和 `platform` 对应 `oem/vendors/<oem>/hgx/`。同厂商、同架构的机型优先复用该目录下的 BMC 实现，`models/` 只维护已确认的机型差异。即使同一 GPU 对应多个整机型号，只要 BMC 行为一致，就继续共用实现和 inventory 配置。

当前 inventory 不接受 `model`。只有实测确认同一 `oem + platform + gpu` 下的机型需要不同处理时，才考虑新增可选的 `model`。届时可用 `model=xe9780` 对应 `dell/hgx/models/xe9780.py`。按能力优先选择机型覆盖，其次是 GPU 对应的已认证实现、厂商 HGX 通用实现、标准协议实现。保留写操作的实机身份校验。

计算节点须显式填写 Redfish 与 IPMI 两套凭据，即使相同；NVSwitch 和电源架可省略整对 IPMI 字段，填写时须成对。NVOS/OS SSH 使用独立的 `os_user`、`os_password`。旧文件将 `bmc_user` 改为 `bmc_username`，`generation` 改为 `gpu`，删除 `system_model`、`model`、`product_vendor`；NVL 保留 `platform=nvl`、整机厂商 `oem` 和明确的 `role`。请先备份并校验独立候选文件，再切换。下面是计算节点组凭据示例。

```ini
[compute:vars]
bmc_username=root
bmc_password=CHANGE_ME
ipmi_bmc_username=root
ipmi_bmc_password=CHANGE_ME
```

[Inventory](COMMANDS.md#inventory)

### hostlist 展开与合并

自实现（不依赖外部 GPL 工具），双向 SLURM/scontrol 风格：

- `expand`（展开，喂给操作）：`node[01-03]`、`node[1-3]`、`gpu[001-003,007]`、
  `x{8..10}`、括号可嵌套、顶层逗号分隔、去重保序。范围按低位宽度补零。
  顶层逗号切分对 `[]`/`{}` 内的逗号免疫（`n[01,03-05]` 是单个表达式）。
- `compact`（合并，`list` 默认）：把一批主机名折叠成
  `vdc1-pro2-n[03-10]-gpu-cp-[01-18]`，等价旧 `nodelist` 的 `pshbak -c`。
  保证 `expand(compact(x)) == x`。

`nodelist` 输出与旧脚本一致：每角色一行、角色名右对齐 15 列（用 hosts.list 的
DeviceType：`PhysicalNode` / `Switch` / `PowerShelf`）：

```
   PhysicalNode: nfs01,vdc1-pro2-n[03-10]-gpu-cp-[01-18],...
         Switch: vdc1-pro2-n[03-10]-gpu-nvl-[01-09],...
     PowerShelf: vdc1-pro2-n[03-10]-gpu-pwr-[01-08],...
```

`nodeping` 输出与旧脚本的 `dshbak -c` 一致：按状态分组，逐组打印 `----` 围栏、
合并后的主机列表、围栏，最后是状态行（`BMC pingable` / `BMC unreachable` /
`No BMC IP found`）。

两者都不再打印额外的 stderr 统计行，保证 `nodelist 2>/dev/null` 与旧脚本逐字节相同。

`nodeping` 旧流程是"先合并保存、再展开逐个 ping"；本工具同样支持把合并后的
表达式（含括号内逗号、多区间）直接作为选择器交给 `ping` 或检查命令。

### 主机选择

选择器支持：组名 / 单主机名 / hostlist 模式，逗号分隔可混用。
传感器和角色状态命令的角色由**命令前缀**决定（`node*`/`nvsw*`/`ps*`）；compute / nvswitch / powershelf
传感器适用范围不同，NVSwitch 不提供 fan 命令，结果不能混在一起看，因此：

- 不带任何参数 → 显示帮助；查角色分组须显式使用 `--all` 或 `--group`；
- 带 noderange → 先解析，再按该角色过滤（跨角色的主机会被跳过并在 stderr 提示）；
- `nodelist`/`nodeping` 不限定角色，覆盖整个 inventory。

```sh
reachable=$(./nodeping --long vdc1-pro2-t10-gpu-cp-[01-18] \
            | awk -F: '/pingable/{print $1}' | paste -sd, -)
./nodetemp "$reachable" --errors-only
```

### 平台、OEM、角色与缓存

`oem.for_device` 按整机厂商、平台和角色分派。HGX 缺少硬件身份时，`gpu` 可提示唯一匹配的已登记机型。NVL 在整机厂商下按机型和角色登记，在机型内部选择组件实现。不要把内部证据字段写入 inventory。

已验证的能力优先直读，显式资源 ID 优先，仅在信息不足时发现所需资源。设备身份与接口可参考 [NVIDIA RMS 硬件兼容表](https://docs.nvidia.com/rms/documentation/reference/hardware-compatibility-list/)。写操作需要按设备和固件版本验证后再注册。

公开的 BMC 接口参考

- [NVIDIA NVSwitch Redfish URI list](https://docs.nvidia.com/networking/display/nvidiaswitchbmcusermanualv8800021040/supported%2Bredfish%2Bscheme%2Buris)
- [Lenovo GB300 NVL72 management interfaces](https://pubs.lenovo.com/gb300-nvl72/management_options)
- [HPE GB300 NVL72 BMC Redfish](https://support.hpe.com/hpesc/public/docDisplay?docId=sd00007150en_us&docLocale=en_US&page=GUID-1D3E5F93-529F-40DD-9E81-3D8DE8FDF8FF.html)
- [Dell XE9780 iDRAC](https://www.dell.com/support/product-details/en-us/product/poweredge-XE9780/resources/manuals)
- [Lenovo HGX B300 XClarity](https://pubs.lenovo.com/sr680a-v4/configure_the_firmware)
- [HPE HGX B300 Redfish](https://support.hpe.com/hpesc/public/docDisplay?docId=sd00007670en_us&docLocale=en_US&page=GUID-2D1518D5-6372-401B-AE97-5F40677DFD0D.html)
- [Supermicro Redfish API](https://www.supermicro.com/en/solutions/management-software/redfish)

### Blackwell 计算机型接入范围

核对 [HGX 认证机型](https://docs.nvidia.com/certification-technology/certified-systems/nvidia-certified-systems/)、
[NVL Qualified Systems](https://marketplace.nvidia.com/en-us/enterprise/qualified-system-catalog/) 和
[RMS 管理兼容表](https://docs.nvidia.com/rms/documentation/reference/hardware-compatibility-list/)。

| 机型 | 接入范围 |
| --- | --- |
| NVIDIA DGX B200/B300 | 归于 HGX。活动启动顺序缺失时读取 `Systems/DGX/SD`。 |
| HPE XD685 / XD690 HGX | XD685 优先 iLO `Systems/1`。XD690 走 OpenBMC 发现。 |
| NVIDIA GB200/GB300 NVL | 共用 `oem/vendors/nvidia/nvl/common.py`，保留 `gb200` 兼容路由。 |
| HPE GB200/GB300 NVL72 | `oem/vendors/hpe/nvl/common.py` 优先 `Systems/System_0`，支持 inventory 覆盖。 |
| Cisco UCS C880A M8 HGX B300 | 优先读取 `Systems/DGX`。 |
| Dell XE9712 NVL | AMI 与 iDRAC 使用标准资源发现。仅凭机型名确定平台，代际以实际报告为准。 |
| Supermicro NVL | `oem/vendors/smc/nvl/common.py` 使用标准只读发现。 |
| Wiwynn、Aivres、KAYTUS NVL | `oem/vendors/wiwynn/nvl/common.py`、`aivres.py`、`kaytus.py` 使用标准只读发现。 |
| Wistron NVL | 沿用现有 Wistron 适配器。 |

Aivres `KRS8000` / `KRS8000V3` 为 GB200，`KRS8500V3` 为 GB300。Aivres 和
KAYTUS 保留独立 OEM 标识。必要时用 `platform=`、`oem=`、`system_id=`
指定设备。新路径待实机验收，写能力按第 7 节单独验证。

### Wistron GB300 NVL 实机接口

[历史实机记录](HARDWARE-VALIDATION.md#wistron-gb300-nvl-实机接口).

### HGX B300 实机接口

[历史实机记录](HARDWARE-VALIDATION.md#hgx-b300-实机接口).

### 按机型和角色实现命令

| 平台 | 应覆盖的命令 |
| --- | --- |
| HGX | 每个机型实现计算节点适用的 `node*` 命令和动作。 |
| NVL | 每种机柜方案覆盖计算托盘的 `node*`、配套 NVSwitch 的 `nvsw*`、配套 Power Shelf 的 `ps*`。 |

用下面的 OEM 能力清单和对应角色的现有命令核对覆盖范围，逐项记录已实现、
待实现和设备不支持的命令或动作，并单独记录实机验证状态。NVL 按配套设备各自的
OEM、型号及接口选择实现。同一 OEM 的不同代际或机型如有接口差异，分别适配。
接口一致时复用标准 Redfish、IPMI 或 NVOS 路径。实现后按第 7 节完成只读实机验收。

### Power Shelf PMC 接入

组件归属在整机机型模块登记。Wistron GB300 使用 Delta。未确认的组合使用只读发现。

在本机型模块登记已实现的组件身份，经真实 Runner 验证产品角色选路。显式未知组件身份须在 I/O 前拒绝。已有仅按组件选路的入口属于历史用法，不证明整机归属；保留其请求契约，不增加兼容层。

记录 PMC 型号、固件、精确请求、完整读数和独立控制证据。Wistron/Delta 及三家 GB300 保留[既有验证范围](NVL-VALIDATION.md)；可选的 Flex/Megmeet/LiteOn 代码不等于新增实机验收。

### OEM 能力清单

以原始 nodetools 脚本为对照。每个机型按能力确认接口。标准 Redfish 查询由共用层实现，OEM 模块覆盖已确认的差异。

| 能力 | 读取入口 | 写入或待补 |
| --- | --- | --- |
| BIOS | `nodebios` 当前值，`pending` 待读取的设置 | 已有 OEM 动作保留。逐项写入、应用时机和重启条件按机型补齐 |
| 启动 | `nodebootorder` 持久顺序，`nodenetboot` 启动与 PXE 信息 | `nodeboot` 一次性覆盖。持久重排、网口绑定按 OEM 补齐 |
| 资产和固件 | `*inventory` 版本，`--details` 厂商/型号/序列号，计算节点 `--gpu`、`nodefru`、`nodefw show` | 完整 FRU 和部件号按机型补齐 |
| MAC 和网络 | `nodemacs` 通过 BMC 查询计算托盘 MAC，部分机型从 PXE 启动项取得 | 按机型补齐计算托盘 MAC 覆盖 |
| 温度、风扇、PSU | `*temp`、`*fan`、`*psu`，含健康状态 | 风扇调速走 OEM。PSU 和温度只读 |
| 虚拟介质 | `nodevm` 查询 | 已有 OEM 支持挂载、推出等动作。新机型按介质协议、启用和插入流程补齐 |
| 日志与任务 | `*eventlog`、`nodetask`、`*inventory --tasks` | 部分适配支持清日志。Dell XE9780 支持撤销待执行作业和强制清空队列。诊断包待补 |
| 电源与控制台 | `*power` 状态，`nodeconsole` SOL | 按机型区分主电源、AUX 与 BMC 重启。NVSwitch/PowerShelf 单独验证 |
| 额外旧工具 | 健康监控、NVLink/UPHY、机箱与平台传感器盘点 | 阈值、遥测周期和告警规则需逐工具对照 |
| 管理控制面 | `nodebmc` 查询 BMC 身份、固件和时钟 | `reset`、`time --set` 按机型支持。账户和网络配置继续按机型补齐 |

任务查询只读，按编号撤销无法表达整队列清理。公共 CLI 通过 cancel_task 和 clear_task_queue 分发，未支持的适配器默认拒绝。当前仅 Dell XE9780 实现这两个动作。RACADM 和作业状态判断保留在 Dell HGX。


`scan` 还会探测 chassis 端点并写入能力映射。缓存键使用厂商、制造商、型号、可用的固件版本以及显式库存覆盖值。普通命令只读映射；没有映射或指定 `--no-cache` 时仍读取设备身份，传感器使用实时发现。

### 扫描缓存（scan）

单个 BMC 会摊开几十个 chassis，哪个 chassis 有什么集合**因厂商而异，且不一定
在 detail 里声明**（Wistron 的 `Sensors` 集合就不出现在 chassis detail 中）。
因此 `scan` 直接探测各集合端点，按 chassis 记录 `Sensors`/`Fans`/`PowerSupplies`/
`Temperatures` 的成员数，以及旧式 `Thermal`/`Power` 单例对象是否存在，连同身份/ODM
一并存到 `~/.cache/nodetools/scan/<identity>.json`（`SCAN_CACHE_VERSION`，改结构时
递增以免误读旧档）。这是工具**唯一的缓存**，且**按机型**而非按地址。

fan/psu/temp 通过 `common.rung_chassis(device, key)` 只遍历"能回答该阶梯"的
chassis（无缓存则回退到实时发现，行为不变）：`Fans`/`PowerSupplies`/`Sensors`/
`Temperatures` 用数量 >0 判定，`Thermal`/`Power` 用存在性。实测 compute 节点
`fan` 0.9s vs 实时 11s、`psu` 8s vs 22s、`temp` 7s vs 17s。同机型重扫任意一台即刷新，
`scan --clear` 删除该机型的模版。

### 所有管理命令的端点选择

这条规则适用于所有访问设备的命令，包括读取状态和执行控制动作。compute tray、
NVSwitch、power shelf 的 Redfish、IPMI 和 OS 接口按同一原则选路。

1. **配置明确时直达。** 用 inventory 中的整机厂商、平台、可选 GPU 和角色选适配器。
   由适配器定义该机型和已验证固件的固定接口，inventory 可用 `system_id`、
   `manager_id`、`chassis_id` 指定资源实例。目标明确后，直接读取或操作已知接口，
   省掉与本次操作无关的身份和集合探测。
2. **布局可变时复用模板。** `scan` 发现并保存机型模板。配置或有效模板无法确定
   目标时，执行范围明确的发现。直读端点不再有效时，走该能力的回退或重新发现。
   可用 `scan` 主动刷新模板，支持 `--no-cache` 的命令可用它做实时核对。
3. **写操作保留校验。** 复用已知路径，同时保留动作所需的目标身份、资源和参数
   校验，以及任务或状态回读。目标无法确认时停止写入。提交结果不明确时，先查
   任务或状态，再决定是否重试。
4. **按命令验收。** 保持现有命令接口和输出格式。测试配置齐全时的请求数、
   配置缺失或端点失效时的回退，以及写后的状态验证。端点差异由厂商适配器处理。

每接入一个新机型，按角色逐条检查命令和动作。已验证的固定端点应接入直读，
并在 inventory 示例中填写 `platform` 和 `oem`，建议用 `gpu` 指示机型。NVL 必须填写 `role`。
对确实随设备变化的资源，仅发现本次命令需要的子集合。提交前记录请求数，
并测试直读失败时的回退及输出是否完整。

Lenovo GB300 的 `nodefan` 是已落地的只读示例。inventory 指定 `platform=nvl gpu=gb300`、
`oem=lenovo`、`role=compute` 时，适配器通过 `inventory_fixed_caps` 声明
`fan` 可以跳过启动探测，一次 GET 读取 `/redfish/v1/Chassis/<chassis_id>/Thermal`。
默认机箱为 `Chassis_0`，同一次响应提供 8 路 PWM 和 16 路 RPM。

Wistron GB300 计算托盘的 `nodefru` 使用 Redfish ID 区分多个系统。`nodemon` 在型号缺失时使用清单中的厂商及 GPU 信息。`nodetemp` 在确认 SSD 传感器缺席后，将对应空温度显示为 NA。相关实测范围见[验证记录](HARDWARE-VALIDATION.md#wistron-gb300-20261216)。

### 直读认证的完成条件

同一厂商、型号、代际和角色默认复用同一套直读布局。仅固件版本变化，继续先走已有的固定端点。新版本按相同请求和读数契约核验。观察到资源路径、字段、单位或完整性规则变化后，才新增布局或固件条件。认证记录仍保留实测固件版本。

仓库入口规则见 `AGENTS.md`。`docs/certified-reads.json` 按“机型、固件、能力”
记录实机证据和正常路径的精确 GET 列表。一个能力通过不能代表整机、其他命令或写操作通过。
历史适配器不因加入此文件自动获得重新认证。

新增或修改已认证能力时，必须完成：
- 配置完整时，从 `runtime.Runner` 经过设备构造、适配器选择和采集，断言完整请求列表及数量。
  不得只测解析函数；正常路径不应访问与该能力无关的根目录、Managers 或集合。
- 测试直读缺失、资源 ID/类型/单位错误、非有限读数和不完整结果的回退；
  同时验证零值、告警状态和显式资源选择。
- 实机复核输出、固件与请求数，补充清单中的证据和未验证范围，运行完整回归。
  不得仅因通用发现能返回结果就宣布认证完成，也不得通过放宽请求数断言掩盖退化。

`tests/test_direct_read_contract.py` 消费认证记录并使用独立传输夹具校验运行时路径。
GitHub Actions 的 `direct-read-contract` 作业运行完整测试。
工作流本身不改变分支保护；仓库设置将该作业要求为必需状态检查后，才会阻止失败更改合并。

本次验证：
- Supermicro `GB NVL`、GB300（BMC `70.02.02.01`）：风扇 1 GET / 24 路、
  HSC 2 GET / 2 路、温度 9 GET / 50 路、进风 1 GET / 1 路、监控 2 GET / 5 路。
  HSC 是托盘直流输入，不是机柜 AC PSU；写操作未因此获得认证。
- Lite-On `PF-1333-7RB` 和 `PF-1333-9RB`，PMC `CM-14MP-1RB` / `r1.3.9`：
  两种型号分别保留证据，复用同一布局。风扇 1 GET / 6 路、PSU 默认 1 GET / 6 路、
  PSU `--details` 8 GET / 6 路、温度 1 GET / 21 路。
  LiteOn GB300 的组件标识仅用于内部样本回放。现场清单填写整机厂商。
  示例同时列出两种 Lite-On 和 Delta。仅身份已核对的现场设备补齐这些字段。

SMC 新增的可选扩展点为 `psu_read_sensors`：已有 `psu_sensor_chassis` 读取整组传感器，
不能表达“仅 GET 两个已知功耗传感器”。新扩展点保留原采集阶梯，只有声明它的适配器会使用，
现有适配器接口和 CLI 不变。SMC 固定路径只注册在 `vendors/smc/nvl/gb300/compute_tray.py`；
GB200 和未知代际继续原有发现流程。

### IPMI 密码双模式

只读 `Ipmi.power("status")` 对瞬时通信故障最多尝试 3 次，退避 0.25、0.5 秒；每次执行遵守单次超时和剩余节点预算。预算不足时保留最后错误。普通 `run`、`raw` 和电源写入不重试，显式后端不自动跨协议回退。传输、预算和 54 节点 CLI 回归见 `tests/test_ipmi_power_retry.py`。

- 默认：`-U user -P pass`（与旧脚本一致）。
- 环境模式：`--ipmi-env` 或 `NODETOOLS_IPMI_ENV=1` → `-U user -E`，
  密码经 `IPMI_PASSWORD` 传入，不进进程表。

优先级：显式 flag > 环境变量 > inventory。

### 输出

字段顺序按对象选择（`report._FIELDS`）：fan 为
`<node>: <id>,<name>,<speed>,<health>`，psu/temp 为
`<node>: <id>,<health>,<reading>`，与旧脚本一致；字段内空格/逗号替换为 `_`，
因此可 `grep -v ,OK`。`--summary` 输出 `<node>: <CAP>,<role>,total=N,OK=N,nonOK=N`。
空结果会输出 `ERROR no readings ...` 且进程退出码为 1。

### 每种机型的 BIOS base / opt（开发约定）

#### 统一配置结构与执行逻辑（硬性要求）

- 所有 OEM 使用一致的配置格式与命名：`OPT_INTEL`、`OPT_AMD` 为
  `{规范属性名: 目标值}` 字典；属性别名单独放在 `ALIASES`。不支持的 CPU
  不应放空配置冒充支持，应明确报告不支持。
- **统一配置策略和执行逻辑，按厂商及 CPU 分别定义 BIOS 字段和值。**
  OEM 仅维护目标配置、字段/枚举映射、资源路径和有依据的固件差异。
- CPU/目标身份识别、字段发现、完整性与类型检查、注册表可写性/允许值校验、
  预览、幂等判断、暂存、错误处理和全部目标回读应复用共享流程。
  新 OEM 不得复制一份完整流程；现有差异逐步收敛到明确、可测试的扩展点。
- 所有入口沿用 `nodebios NODE opt --dry-run` 和 `nodebios NODE opt`；
  预览不写入。身份歧义或必需策略无法满足时拒绝写入；可选性能项逐项判断，
  缺失或不适用时输出具体原因，不得因此放弃其余已确认支持的项。
  缺少固件 BIOS 选项说明时继续检查已有样例和有依据的 OEM 值映射，不猜测枚举 ID。
- 保留 ETag、暂存地址、显示值/数字 ID 等真实固件差异；不得为统一代码而删除
  厂商必要校验。新增共享行为须回归已有 OEM 的请求、输出和失败语义。
- 统一目标为每 CPU 插槽一个 NUMA 域并关闭 CPU 虚拟化：
  Intel SNC/VMX 关闭；AMD NPS1、SVM 关闭，并检查额外 NUMA 拆分。
  SPEC 正式报告提供候选参考，不能覆盖用户策略或替代实机验收。
- `base`、`opt`、手动 `--set` 分开维护。共享化不暗中扩展 base 写入范围，
  不改变明确的手动设置；opt 不自动重启；暂存、激活、OS 拓扑与性能分别验收。

现状：SMC 与 Aivres/KAYTUS 的目标字典命名已统一，CPU 和路径检查已共享；
注册表、预览、暂存及回读仍有各自实现，列为后续共享流程整合项。

#### NUMA、虚拟化与参考来源

- **统一目标：每个 CPU 插槽一个 NUMA 域，并关闭 CPU 虚拟化。**
  Intel 设置 SNC=Disabled、VMX / Intel Virtualization Technology=Disabled；
  AMD 设置 NPS1、SVM=Disabled，并关闭 L3 Cache as NUMA 等额外拆分；禁止用 NPS0
  合并跨插槽 NUMA。重启后用 lscpu / numactl 核对 CPU 插槽数、NUMA 域数和 CPU/内存归属。
  字段缺失、含义或关闭值不能确认时，明确失败，不静默跳过。
  SPEC 中启用 SNC 或 CPU 虚拟化的设置不得覆盖此要求。手动 --set 仍由操作者明确指定。
- **CPU 参考配置可以到 [SPEC CPU 网站](https://www.spec.org/cpu/) 查找。**
  优先正式结果报告中的实际 Platform Notes，匹配 CPU、OEM、机型、主板和 BIOS；
  记录报告编号、URL、所采用参数及不采用项的原因。通用 flags 仅说明选项，不能证明实测启用。

- 每种计算机型分别维护 `base`（基础配置）和 `opt`（候选性能优化）。
  按 OEM、实际型号、平台/代际和 CPU 架构逐个实现，不要求一次完成全部机型。
  未实现的优化必须明确报告不支持，不能回退为状态查询或套用其他机型。
  保留既有 `base` 兼容行为；新增 `opt` 不得暗中扩大 `base` 的写入范围。
- GPU 裸机基线关闭 SNC 和 CPU 虚拟化，保留 NUMA。SMC 的 EPB 由 OS 控制：
  `PowerPerformanceTuning=OS Controls EPB`；不强制修改
  `ENERGY_PERF_BIAS_CFGMode`，不把 OS 运行时 EPB 推断为该 BIOS 显示值。
- BIOS 参数可参考 SPEC CPU 正式提交。优先同 CPU、同 OEM、同机型；
  记录官方链接、报告编号、CPU、主板、BIOS 版本及实际采用的参数。
  分清报告 Platform Notes 与通用 flags 说明；后者列出选项不代表报告启用了它。
  明确单/双路、内存、SNC 和工作负载差异，不把 CPU 跑分配置标为 GPU 最优。
- `opt` 复用共享 CLI/传输，机型参数、注册表检查与路径放在 OEM 适配器。
  提供 `nodebios NODE opt --dry-run`；区分必需策略与可选性能候选，检查本次采用字段的类型和允许值后暂存，
  回读全部已采用目标。必需项失败须阻止写入；可选项不能采用须逐项解释，不静默跳过。
  新增 `opt` 不自动重启；暂存、重启后的 active 回读、性能验证分别记录。
- **每个认证/复核机型必须留存脱敏实机样例、型号/固件清单、校验和与回放。**
  base 与 opt 的写入/生效分别验证，记录来源、时间、代码版本、原值/目标值、
  生效条件、回退方式及已知例外。纯软件测试不构成硬件写入或性能认证。
  沿用前述归档门槛；样例缺失、注册表或写入未验证时必须列为未完成验收。

SMC HGX `SYS-822GS-NBRT`（B200）和 `SYS-822GS-NB3RT`（B300）首批
`opt` 目标为：WorkloadProfile/SNC/IntelVirtualizationTechnology=Disabled，
PowerPerformanceTuning=OS Controls EPB，LatencyOptimizedMode=Enabled。
LLCDeadLineAlloc、KTIPrefetch、StaleAtoS 保留现值及已有暂存值。重复执行 opt 不会将其重置。
不改 C-state、SMT、内存频率和 MMIO；`base` 仍只有原先两项。
SMC HGX 的 Intel 配置现按能力选择，不再要求上述型号白名单。必须具备全部 5 项
字符串属性，且当前固件注册表允许目标值、字段可写；缺项时整套拒绝。
尊重显式 system_id，使用系统公布的 BIOS 和 @Redfish.Settings 暂存链接，
链接必须位于所选资源之下。只有上述两款已有型号在 Systems/1 下允许沿用
缺少链接时的 Bios/SD 兼容路径。固件若报告非 x86 架构则拒绝此配置；
新型号还须确认 CPU 厂商为 Intel：优先读取 ProcessorSummary，必要时沿所选系统的
Processors 链接读取全部 CPU。无法确认、列表不完整或混合厂商均拒绝写入。
已有两款型号在缺少 CPU 信息时沿用实机证据确认的 Intel 身份。
AMD 虽然也是 x86，仍明确报告尚无 AMD opt 配置，不能套用 Intel 参数。
AMD 手动 --set 不受此限制。SMC NVL 仍不支持此配置。
其他型号可按能力匹配通用适配，其实机验收须分别完成。手动 --set 保持独立。
以下为八项配置的历史验证记录。HGX125（B200，BIOS 1.5）已验证
opt 暂存回读及电源循环后的 8 项 active 值；NUMA 从 4 恢复为 2，
8 张 B200 及 Slurm 注册通过验收，保留 DRAIN。
B300 四组固件/BIOS 布局的 opt 只读预览已通过；BIOS 写入、生效及 GPU 性能收益待验证。证据见 `hardware/smc/hgx/sys-822gs-nbrt/bios-profiles/`。

参考：SMC SYS-112H-TN / X14SBH，单路 Xeon 6760P，BIOS 1.2，
SPEC CPU2017 报告 cpu2017-20250506-48072 与 cpu2017-20250506-48074：
https://www.spec.org/cpu2017/results/res2025q2/cpu2017-20250506-48072.html
该报告的 HPC/SNC=Enabled 不照搬；仅参考其缓存/预取候选。
低延迟模式另参考 Intel 826934（Xeon 6 Performance and Power Profiles）。
SMC opt 写入前须检查当前固件注册表，不能假定所有固件允许相同值。


#### BIOS 优化的逐项评估与适配

- 将 SPEC CPU 配置中的每个参数作为独立候选，逐项记录采用依据或排除原因。按[GPU 服务器基线](CPU-OPTIMIZATION.md#bios)选值。依据 SPEC 调整缓存或预取默认值前，须提供目标 GPU 负载的对照结果。
- 优先复用已有导出资料和离线结果，针对影响当前任务的证据缺口开展定向查询或只读采集。
- 区分必需策略与可选性能项。每插槽一个 NUMA 域、关闭 CPU 虚拟化为必需策略；相关字段或目标值无法确认时，报告具体阻塞项并停止写入。
- 按字段存在性、CPU/BIOS 适用性、类型、允许值及来源评估可选项。缺失、只读、含义歧义或编码未确认的项目保留原值，输出原因；其余已确认支持项继续适配。
- 固件缺少 BIOS 选项说明时，依据匹配机型/BIOS 的已有响应、厂商资料及有明确来源的 OEM 值映射确认支持情况。记录映射适用范围和待验证的写操作。枚举值须有可追溯依据，固件说明须保留原始内容。
- 预览列出采用项、当前值、待生效值、目标值及排除项。写入前校验全部必需项和采用项，提交选定配置并完整回读。重启须单独执行；参考配置、暂存、生效及性能分别记录验证结果。
- 完成有证据支持的适配范围，逐项列出剩余问题、影响及所需验证。

### Aivres / KAYTUS BIOS opt

按 CPU 和逐项 BIOS 能力选配置。必需策略为关闭 SNC/VMX、保留 NUMA；AMD 使用
NPS1、关闭 SVM/L3 NUMA 拆分。已公布的 Node/Socket Interleaving 和 Virtual NUMA
也须关闭。可选性能项逐项采用、逐项解释排除原因，不能因少一项而整套放弃。

优先验证固件提供的 BIOS 选项说明。Intel KR9288-X3-A0-F0-01 / BIOS 04.00.07
另有已有样例支持的原生字符串映射，适用于未提供说明的固件；不猜数字编码，不伪造固件数据。
当前七项目标为关闭 SNC、VMX 和 Virtual NUMA，开启 NUMA、Hardware Prefetcher 和
Latency Optimized Mode，KTI Prefetch 设为 Auto。两项预取设置仅用于上述 Intel 型号和 BIOS 版本。
保留 LLC Dead Line Alloc、Stale AtoS 及编码未确认的 EPB。
BMC 2.03.ef 和 2.03.ee 的实机只读预览使用调整前的预取值。当前配置已通过离线回放。
只有必需策略无法验证才阻止写入。
未知型号/BIOS 没有对应值映射时不能套用此路径；AMD 不使用 Intel 映射。

预览不写入；暂存使用父 BIOS ETag 和公布的 Settings 链接，回读全部采用项，不自动重启。
真机写入、生效、OS NUMA 和性能尚未验证。`base` 与手动 `--set` 不变。
逐字段来源和范围见 [说明](hardware/aivres/hgx/kr9288-x3/bios-profiles/README.md)。


## 6. 如何扩展

<a id="shell-prototype"></a>
### Shell 探索与 Python 实现

在仓库根目录使用 Bash 和 jq。直连时导出三个变量，查询清单节点用 `-n`，离线读取快照用 `-f`。按实际返回的 ID 选择路径。

```bash
export bmc_ip=192.0.2.10
export bmc_username=admin
read -rsp 'BMC password: ' bmc_password
echo
export bmc_password
./rf
./rf Chassis | jq -r '.Members[]."@odata.id"'
./rf -n HGX436 /redfish/v1/Chassis/1/Power | jq '.PowerSupplies[]'
unset bmc_password
```

用 SMC B200 快照对比六个电源的 `nodepsu` 输出。展开集合提供编号和健康状态，沿各自的 Metrics 链接读取功率。用单引号保留 `$expand`。

```bash
(
set -eo pipefail
f=docs/hardware/smc/hgx/sys-822gs-nbrt/redfish-archives/supermicro-hgx-b200-sys-822gs-nbrt-bmc-01.07.07.00-20261218-active.redfish.json.gz
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
./rf -f "$f" 'Chassis/1/PowerSubsystem/PowerSupplies?$expand=.' |
  jq -er '.Members[] | [.Id,.Status.Health,.Metrics."@odata.id"] | @tsv' |
  while IFS=$'\t' read -r id health uri; do
    ./rf -f "$f" "$uri" | jq -er --arg id "$id" --arg h "$health" '
      def watts: if . == null then "NA" else "\(round)W" end;
      "snapshot: \($id),\($h),in=\(.InputPowerWatts.Reading|watts)/out=\(.OutputPowerWatts.Reading|watts)"'
  done > "$tmp/shell"
./nodetools redfish replay "$f" nodepsu > "$tmp/python"
cat "$tmp/shell"
diff -u "$tmp/shell" "$tmp/python"
)
```

预期输出六行，diff 无差异。适配新机型时，用 jq 查看 JSON，用 awk 试验筛选条件。确认输出后，将原型、样例和目标 OEM 交给 Codex。临时脚本保留在仓库外，可复用的管道整理到 LOG-ANALYSIS。快照只补采缺失资源。`-x` 写入 stderr，终端会显示密码，请勿分享调试记录。

以用户确认的 Shell 原型和输出样例为验收依据。在对应 OEM 实现厂商逻辑。用同一输入比对并测试字段、顺序、单位、精度、缺失值、零值和异常。过滤、排序、去重或改变语义前须取得用户确认。


### 新增一个对象（fan/psu/temp 之外的 subject）

1. 在 `config.CAPS` 加入对象名（`arguments.SUBJECTS` 由它派生）。
2. 新建 `caps/<subject>.py`，实现 `collect(device) -> list[reading]`，
   用 `caps.common.first([...])` 串起多个回退步骤；复用 `caps/common.py` 的工具。
3. 在 `caps/__init__.py` 的 `COLLECTORS` 注册。
4. 如需控制动作，在 `runtime.Runner._control` 里加分派。
5. `arguments.SENSOR_COMMANDS` 会为每个前缀自动生成 `<prefix><subject>` 命令。
6. 补 `tests/test_caps.py`：用 `FakeRedfish` 造 JSON 响应断言解析结果。

若对象只对某一角色有意义（如 `inlet` 仅 compute），**不要**加进 `config.CAPS`：
改为在 `arguments.SENSOR_COMMANDS` 里显式登记一条 `<prefix><subject>`（其余
`COLLECTORS`/`report._FIELDS` 照常注册），这样不会给其他角色生成空命令。
需要运行期参数时，收集器从 `device.options` 读取（`runtime.build_device` 已挂载
本次运行的 `Options`），并在 `build_parser` 里为该 subject 单独加 flag。

若对象只落在单个 chassis 上（如 `inlet`），不要用 `temp.collect` 遍历全部 chassis：
BMC 的 `ThermalMetrics` 单次响应就慢（并发轰同一 BMC 还会成倍放大），改为按
`config.DEFAULT_CHASSIS` 优先顺序逐个探测、首个命中即返回（如 `caps/inlet._find`）。
不需要 scan 模板的对象可在 `runtime._PROFILELESS_CAPS` 登记，跳过身份读取。
最好在 `tests/test_caps.py` 用计数 `FakeRedfish` 断言只发了一次请求。

### 新增一个信息对象（subject）

1. 在 config.INFO_SUBJECTS、INFO_ACTIONS、INFO_READ_WORDS 声明角色、动作和只读词。
2. 新建通用 subjects/<subject>.py handler，复用校验/输出工具，专用行为调用适配器接口。
3. 登记 handler、公开命令、包入口和仓库启动器。
4. 在 Oem 声明公共接口，厂商/机型目录实现差异；通用 handler 不加入厂商端点分支。
5. 经真实 Runner/CLI 检查选路、精确请求、完整结果、失败及显式资源，同次更新帮助、示例和指南。

### 新增一个角色前缀

在 `config.ROLE_PREFIXES` 加 `前缀→角色`（如 `ib` → `ibswitch`），并在 inventory
里加对应分组；命令与 `_role_hosts` 的过滤会自动生效。

### 新增一个 ODM

1. 先读标准和检查表，查已有匹配样本。
2. 在 `oem/vendors/<vendor>/generic|hgx|nvl` 添加机型入口；NVL 交代 compute_tray、nvswitch_tray、powershelf。可复用厂商协议基类，不得继承另一具体机型。
3. 在 OEM 注册表/目录登记实际身份、角色、代际和机型，仅增加有依据的别名；整机归属与组件身份分开。
4. 专用端点、布局及语义经公共钩子放在厂商适配器；caps/subjects/transport 不新增厂商分支。完整 powershelf 实现按产品独立。
5. 经过 Runner/CLI 检查选路、默认精确请求、完整性、显式覆盖和范围内回退；优先回用已保存证据，未覆盖范围单列。
6. 同次更新唯一 inventory 示例、支持/证据记录和相关文档，按第 7 节验证后推送。

### Lenovo GB300 compute tray 风扇控制

- `nodefan NODE auto` 用 `ipmitool raw 0x3a 0x05 0x00` 将风扇控制交回 BMC。
- `nodefan NODE max` 先用 `ipmitool raw 0x3a 0x05 0x01` 切换到手动，再用
  `ipmitool raw 0x3a 0x03 0xff 0x64` 设置 100% PWM。写入失败时尝试恢复自动控制。
- `--dry-run` 显示命令顺序。用 `nodefan NODE check` 回读各路 PWM 和 RPM。

`nodefan` 的路径选择见[所有管理命令的端点选择](#所有管理命令的端点选择)。

### 新增一个传输

新增 `transport/<name>.py`，暴露最小接口（如 `get/post`），在 `runtime.build_device`
里按需装配到 `Device`。错误统一抛 `errors.TransportError`。

## 7. 测试与验证

DGX B300 的 `nodebios pending` 读取 `/Bios/SD`，已在 dgx-02 验证读取路径。
手动 `--set` 复用机型、版本和 Registry 校验，提交后回读。

2026-12-23，40 台 DGX B300 通过 `--set` 暂存 `PctEnable=Disable` 和 `ProcessorVmxEnable=Disable`，重启后启动 ID 全部变化。160 个有 CPU 的功耗域中，`intel-speed-select perf-profile info` 均显示 SST-TF 和 SST-CP 关闭，`core-power info` 均显示 CLOS 关闭。所有节点均无 `vmx` 标志。Redfish 当前值与待生效值在 21 台上均为 Disable，在 19 台上均为 Enable。未验证再次重启后的持久性。

现场运行 `ibswhc` 时，24 台 Q3400（16 台 Leaf、8 台 Spine）均返回健康检查结果，Health 均为 OK，21 台返回了 TmpNG 历史记录。

2026-12-22，`ibswmon` 在同一批 24 台 Q3400 上完成单次采样。每台均返回两侧温度、F2B 风向、28 个风扇读数和 8 个电源读数。

DGX B300 的 `nodemacs` 默认仅查询主机和 BMC 的 EthernetInterfaces。保留虚拟和断链接口。IB、PCIe 和 BF3 端口关联用于离线验收，不加入默认查询或输出。

### DGX B300 进风温度兼容性检查

仅对 `_PLATFORM_MODULES` 的 `hgx/dgx/compute/b300` 条目，`tests/test_vendor_layout.py` 在历史能力 `fan, psu` 之后要求追加 `inlet`，顺序固定。`docs/certified-reads.json` 必须有唯一匹配的 `dgx_b300_inlet` 已验证记录（DGXB300，BMC 01.01.44）。`nodeinlet` 使用 `TEMP_AMBIENT` 的 `ReadingCelsius`。保留历史基线和其他机型的原检查规则。

修改前评估对其他机型、共享命令和现有用户的影响。预计会影响其他用户时，先告知维护者受影响的范围、行为变化和验证方案。回归中发现跨机型影响时，立即报告具体机型、命令、复现结果及处理建议。

### 单元测试

复用已有的项目虚拟环境。没有项目环境时可自行创建临时 venv，例如在 BCM 上从仓库根目录执行：

```sh
test_venv=$(mktemp -d "${TMPDIR:-/tmp}/nodetools-test.XXXXXX")
python3 -m venv "$test_venv"
. "$test_venv/bin/activate"
```

激活项目环境后，从仓库根目录安装项目和测试依赖，再运行测试：

```sh
python -m pip install -e . pytest
python -m pytest -q
```

覆盖：hostlist 展开、inventory 解析/优先级/生成、选择器、输出格式与
`grep -v ,OK` 兼容、ODM 注册、三个传感器对象对 `FakeRedfish` 的解析、信息对象
（power/eventlog/inventory 的 IPMI 默认、nvsw/ps 固定路径、Dell/Lenovo/SMC/AMI
覆盖、冒号后空格差异）、scan 缓存（写入/版本不符忽略/`rung_chassis` 命中与回退）、
`odm_for` 只读 profile（有/无/空 odm）、`InfoRunner` 在传输失败且无输出时报
`BMC unreachable`、`nodelist` 无参列出全部、其余命令无参打印帮助并以 0 退出（不报错）、
可达性检查、每节点 deadline
（`subprocess` 打桩，不依赖网络）。缓存测试用 `tmp_path` 覆盖 `SCAN_CACHE_DIR`。

### 管理命令变更的推送前验收

变更 CLI、共享派发、传输或 OEM 适配时，先列出受影响的命令、后端、角色和机型。
补齐实际命令入口的自动回归，再运行完整的 `python -m pytest -q`
和 `git diff --check`。现有 CI 会运行这些回归。

| 范围 | 自动回归至少覆盖 |
| --- | --- |
| 公共 CLI | 默认用法和显式后端，单节点和批量选择。核对每节点输出、诊断、退出码和后端请求；单节点失败或超时仍应保留其余结果。 |
| `nodepower` | 默认 IPMI 与显式 Redfish，单 Systems、主机加辅助 Systems、多个候选及显式 `system_id`。混合布局与超时放在同一批次。写入时核对目标与动作，目标存在歧义时断言没有写请求。 |
| `nodeboot` | 默认 IPMI 和显式 Redfish；核对一次性启动请求、支持的启动目标、失败输出，以及目标有歧义时拒绝写入。 |
| `nodeconsole` | 默认 IPMI 与显式 SSH，打开与关闭分派、批量关闭错误、TTY 正常退出与断线、SSH 日志不记录输入。 |

对有实机的受影响机型与接口布局，用现场 inventory 跑只读检查，包含代表性的
批量选择器和并发参数。若问题来自用户的批量用法，用原命令及参数复测并逐节点
核对；如需提高超时或降低并发，单列重试结果。记录机型、固件、命令、节点范围、
成功数和失败原因。设备写入和认证后的 SOL 会话在获准的设备上单独验收。

推送前分别汇报自动测试、实机只读和实机写入或交互的结果。缺设备、缺授权、
超时或能力未测时逐项标记。实机验收结论仅适用于已验证的机型、固件和动作。
BMC SSH 握手仅证明 SSH 服务可达，SOL 验收须实际进入串口并能退出。

HGX609（Supermicro HGX B300）实测通过 `nodeconsole HGX609 --ssh --console` 完成认证，在 ATEN SMASH-CLP 1.05 执行 `start /system1/sol1` 后收到固件的串口退出提示，按 `Ctrl-]` 退出码为 0。

Aivres HGX390（IPMI 报告 BMC 固件 2.03）SSH 认证与断开通过。登录进入 `/smashclp>`，固件帮助未列出 SSH 串口入口。IPMI `sol info` 返回 Enabled，此次未打开 IPMI 串口。

<a id="live-inventory"></a>

### 真机冒烟（改接口后必做）

从项目根目录执行实机验证。先核对本地 `inventory.ini` 中的主机别名、BMC 地址和角色。已有配置直接复用，避免覆盖现场文件。缺少时，参照 [inventory.example.ini](../inventory.example.ini)，使用已获授权的现场配置创建权限为 `0600` 的 `inventory.ini`。公开示例只保留占位信息。

默认直接运行 CLI，省略 `-i`，验证默认库存加载。用户指定其他文件或需要隔离测试时可用 `-i`，并在结果中注明。确认 Git 已忽略现场文件，禁止将其加入提交。下例中的 `dl380` 换成实际计算节点别名。

```bash
git check-ignore -v inventory.ini
./nodefan dl380
./nodefan dl380 --details
./nodepsu dl380
./nodetemp dl380 --summary
```

**注意**：`nodefan NODE auto` 和 `nodefan NODE max`会真正改动设备状态，
测试时先在单台、且确认可回退的机器上做，不要整批跑。

### 风扇读数

接入时按机型固定 `nodefan` 显示单位。默认 RPM，确认仅提供 PWM 或百分比的机型声明 `fan_display_unit = "%"`。RPM 缺失时显示 NA 或明确报错，即使仍有 PWM 也不切换单位。禁止把 PWM 或百分比换算成 RPM。`nodefan NODE --details` 按编号、名称、数值、单位、健康状态列出全部通道（含 PWM）。保留零转速和缺失值的区别。健康检查、汇总和 JSON 保留全部通道。

### 风扇调速实机验收

新增或修改风扇调速适配时，每个受影响的 OEM 和机型都要在一台获准调速的代表机上
用实际 CLI 验证。记录机型、BMC 固件版本和测试的风扇。单元测试和 `--dry-run`
只能证明命令选择正确，实机验证应包含以下步骤。

1. 先用 `nodefan check` 记录基线 RPM 和健康状态。BMC 提供调速模式时，也记录当前模式。
2. 实际执行 `nodefan <节点> max`，记录命令结果。等待转速稳定后重新读取同一批风扇，
   核对转速或 BMC 提供的目标 PWM 是否符合最大档预期。
3. 实际执行 `nodefan <节点> auto` 并读回。能查询模式时确认已恢复自动模式，同时检查
   转速和健康状态。测试以恢复计划规定的模式结束。即使最大档只执行了一部分，也要尝试恢复
   并核对结果。
4. 分开记录 CLI 返回、BMC 响应、转速读回和恢复结果。只有写入成功、观察到预期行为，
   且恢复已验证时才标为通过。需要直接调用 BMC 才能恢复时，记录恢复成功，并将 CLI
   操作记为失败。没有可用代表机时标记为待实机验证。

### RemoteMedia 实机验收

排查挂载失败和 URL 残留先按[介质网络指南](VIRTUAL-MEDIA-NETWORK.md)检查任务、实际来源、NAT 和回程。新增 `diagnose` 是公共只读动作，复用适配器 status；HTTP/网络逻辑不含厂商分支。DiagnosticReport 保留失败时的部分检查和非零退出码；不改变挂载准备或控制行为。

新增或修改虚拟介质适配后，在代表性设备上按机型、BMC 固件和共享协议做一次挂载与弹出。

1. 用 `nodevm HOST status` 记录起始槽位状态，选空槽和小型测试 ISO。
2. 用 `nodevm HOST mount URL` 挂载。共享需要认证时，传入 `--vm-user` 和 `--vm-password`。
   再运行 `status`，核对目标槽位为 `inserted=True`，镜像地址对应测试 ISO。
3. 用 `nodevm HOST eject URL` 弹出测试镜像。适配器只支持无 URL 弹出时，
   先确认唯一挂载的是本次测试 ISO，再用 `nodevm HOST eject`。
   再运行 `status`，核对目标槽位为 `inserted=False`，其余槽位保持原状。
4. 记录机型、BMC 固件、共享协议、槽位和两次回读结果。没有代表性设备时标记为待实机验证。

#### CIFS 测试共享

Debian/Ubuntu 可安装 `samba` 和 `smbclient`。创建用于测试的本地账号，
用 `smbpasswd -a ISO_USER` 设置 Samba 密码，并授予该账号目录访问及 ISO 读取权限。
可在现有 Samba 配置中加入以下共享，将 `ISO_USER` 替换为实际账号。

```ini
[share]
    path = /var/www/html/isos/
    read only = yes
    valid users = ISO_USER
```

把测试 ISO 放入共享目录。用 `testparm -s` 校验配置，加载配置后用
`smbclient //SMB_HOST/share -U ISO_USER -c 'ls'` 检查认证及文件可见性。
确认 BMC 自身能访问 Samba 主机的 TCP 445。Wistron GB300 使用
`smb://SMB_HOST/share/probe.iso`，协议支持范围以各适配器的实测为准。

### 按机型做只读实机验收

新增或修改设备接口时，按实际设备型号维护验收记录。HGX 和 NVL 应分别对每个可用机型
选至少一台代表设备，逐个运行该机型适用的 `node*` 只读命令。即使是同一 OEM，
不同代际或使用不同管理接口的机型也分别验证。NVL 还要对该机型配套的每种
NVSwitch 和 Power Shelf 选至少一台代表设备，各跑一遍适用的只读命令。

| 对象 | 只读覆盖范围 |
| --- | --- |
| HGX / NVL 计算节点 | `nodeping`、`nodefan`、`nodepsu`、`nodetemp`、`nodeinlet`、`nodemon`、`nodepower status`、`nodeeventlog status`、`nodeinventory`、`nodebootorder`、`nodenetboot list`、`nodemacs`（必验）、`nodebios status` / `pending`、`nodevm status`、`nodefru`、`nodebmc` / `time`、`nodetask`、`nodefw show` / `status` |
| NVSwitch | `nvswpsu`、`nvswtemp`、`nvswpower status`、`nvsweventlog status`、`nvswinventory` |
| Power Shelf | `psfan`、`pspsu`、`pstemp`、`pspower status`、`pseventlog status`、`psinventory` |

同时验证改动涉及的其他只读入口。`nodetask` 先列任务，有记录时用 BMC 返回的真实 ID
查详情。用 `nodenetboot list` 查 PXE 项，用 `nodebootorder` 查完整启动顺序。只读验收不执行电源控制、清日志、改 BIOS 或启动项、
变更虚拟介质、重启 BMC、改时钟或刷写固件。

记录平台、OEM、实际型号、BMC 或 NVOS 版本、代表节点、命令和结果。核对关键字段与
设备接口返回一致，并区分通过、失败、不支持、无实机。没有实机的组合标为待实机验证。

#### HGX 只读命令实机记录

[历史实机记录](HARDWARE-VALIDATION.md#hgx-只读命令实机记录).

#### MAC 快照采集与验收

补录快照使用本次采集日期命名，同日再次更新时增加修订号。将上一版文件名、提交、SHA256 和完整的 previous_capture 历史链写入机型清单，同步更新引用及校验文件。新增计算节点快照时，在 tests/test_nodemacs_legacy.py 中核对各 OEM 的默认输出字段和顺序，专项样本注明覆盖范围。提交前执行以下检查。

    python -m pytest -q tests/test_hardware_material_layout.py tests/test_nodemacs_legacy.py tests/test_collection_integrity.py

MAC 采集的交付对象是可重复验证的“网卡—端口—MAC—物理位置”映射。先列明本机型实现所依赖的资源，复用匹配快照，沿相关链接补齐必要响应。完整性以功能所需字段和关联为准，不遍历无关 Redfish 资源。

| 资料 | 必须保留的内容 | 用途 |
| --- | --- | --- |
| 身份与布局 | 厂商、机型、角色、BIOS/BMC 版本、所选 System/Manager/Chassis ID | 确认样本适用范围，保留原始上报身份 |
| 主机 EthernetInterfaces | 完整集合、分页及各成员；Id、Name、Description、MACAddress、PermanentMACAddress、UEFI 路径、已提供的链路/速率和关联链接 | 保留物理口、虚拟口、未接线端口及现有字段 |
| NetworkAdapters | 完整相关网卡成员；型号、厂商、部件号、位置，以及 Ports/NetworkPorts、NetworkDeviceFunctions、Controllers 和 PCIe 关联 | 确认实际网卡清单，识别 BF3/CX 系列及实际卡数 |
| Ports/NetworkPorts | 集合、分页和端口详情；端口编号、全部关联地址、链路、速率及物理端口/功能关联 | 保留每个端口及地址，不以 Up/Down 决定是否采集 |
| NetworkDeviceFunctions | 功能成员、Ethernet 当前/永久 MAC、物理端口分配和 PCIeFunction 链接 | 补齐地址来源并关联物理网卡 |
| 相关 PCIeDevice/PCIeFunction 与位置 | 型号、槽位、ServiceLabel、已有 segment/domain、bus、device、function、BDF 和关联链接 | 将 MAC 对应到具体网卡、槽位和 PCI 位置 |
| BootOptions 与当前启动顺序 | 每项 Id/BootOptionReference、DisplayName、Description、完整 UefiDevicePath；当前 BootOrder | 保留旧 GB200 的启动项、MAC、PCI/UEFI 路径信息；支持与 nodebootorder 交叉核对 |
| Manager EthernetInterfaces | 完整集合、分页和成员详情；接口编号、名称、MAC/永久 MAC 及已有辅助字段 | 保留旧默认 BMC 输出，区分管理口、hostusb/hmcusb 等接口 |
| 机型网络拓扑依据 | 实际 BF3 数量、每张卡的端口、MAC/PCI 对应和厂商或已有实测依据 | 识别南北向网卡；方向标识须有明确依据 |

按实际固件选择地址字段和关联路径，保存代码使用的原始响应。集合中的链接不是成员详情；网卡型号、启动项 MAC、PCI 位置分别存在时，必须保留足以连接三者的资料。GB200/GB300 按实际设备核对 BF3，一张或两张都应覆盖，不能硬编码卡数、MAC 行数或仅保留启动项编号。

新增或迁移机型时执行以下验收：

1. 建立端口对照表：资源 ID → 网卡型号/卡标识 → 端口 → MAC → 槽位/PCI → 实际输出行。列明主机、BMC、虚拟接口及 BootOptions 来源；同一张卡的多个端口分别核对。
2. 对照已验证旧脚本的实际输出表达式。旧 GB200 的 OS 记录包含启动项、MAC 和 PCI/UEFI 路径，BMC 记录包含接口编号和 MAC。迁移须逐项保留这些信息；新增厂商字段由 OEM 自行维护。
3. 用真实 Runner/CLI 在快照上运行默认 nodemacs 和相关 nodebootorder 查询，逐行、逐字段、逐顺序核对。缺少网卡身份或定位信息时，不能仅凭“MAC 已返回”通过。BF3 端口无法对应到卡或 PCI 时，明确标为关联缺口。
4. 验证 Down、零地址、空字段、多地址、完整分页及物理/管理/虚拟接口。原值和记录保留，MAC 查询不使用 PXE 选口的过滤或去重规则。
5. 脱敏保留 JSON 类型、资源链接、PCI/UEFI 路径结构和跨资源关联。各处同一地址使用一致替代值，覆盖结构化字段及启动项文本中的地址。不能以 DisplayName 替换 UefiDevicePath，也不能为脱敏删除定位字段。脱敏后重新执行相同回归。
6. 在机型清单中记录已覆盖端口、所用响应和具体缺项：缺哪条 URI、哪个字段、哪种卡/端口关联，以及影响哪个命令。区分“尚未采集”和“设备确认未提供”；预算结束、快照已保存或部分回放通过均不表示完整。
7. 所需关联和字段核对完成后才声明 MAC 范围验收完成。存在缺项时保留可用资料和输出，明确未完成项；以后有设备时仅补相应 URI，不要求整批重测。

上述清单限定在本次 MAC/启动项验证所需范围。其他 BIOS、传感器、日志或固件数据按各自任务确定采集范围。

#### 计算托盘 MAC 验收

SMC GB300 读取展开的 BootOptions 和 Manager EthernetInterfaces。保持两种 CSV 格式、manager_id 覆盖、成员顺序和完整 UEFI 路径。实机交叉验证使用永久 MAC。PXE 名称末尾的连续 12 位地址、冒号格式和 MAC() 内地址须一致脱敏。物理关联保留在机型清单，不能按启动编号或行序猜测。

每种计算托盘的机型、代际和 BMC 固件组合都必须按 [CAP-MAC](BMC-ADAPTATION-STANDARD.md#CAP-MAC) 验证 `nodemacs`。新机型先核对实际网卡和端口清单；在厂商适配器中保留 MAC、接口标识及可用的型号、槽位、BDF、链路、速率字段，各厂商格式分别维护。通过真实 CLI 与原始响应或已验证旧输出逐行、逐字段、逐顺序比较，保留默认管理接口和 Down 端口。记录证据、缺失和未验证范围。仅需访问 BMC，可在安装操作系统前执行。

```bash
./nodemacs 'HGX[390,654]'
```

| B300 机型 | 已验收 BMC 固件 | 默认 MAC 记录行数 / GET | `nodemon` GET |
| --- | --- | ---: | ---: |
| Supermicro SYS-822GS-NB3RT | 01.07.04.00、01.12.02.03、01.12.05.00 | 9 / 11 | 3 |
| Aivres/KAYTUS KR9288-X3-A0-F0-01 | 2.03.ee、2.03.ef | 18 / 31 | 1 |
| Dell PowerEdge XE9780 | 1.30.60.52 | 4 / 1 | 4 |

Supermicro 使用系统 EthernetInterfaces，Aivres/KAYTUS 使用机箱 NetworkAdapters 的端口及设备功能。
每个固件组合的 GET 顺序、读数和脱敏 fixture 见 `certified-reads.json`。这三款 B300 可以用
inventory 中的 `oem`、`platform=hgx` 和 `gpu=b300` 启用机型直读，参见 `inventory.example.ini`。
Dell 从接口 ID 识别任意两个槽位的双口卡。其他布局逐项核对接口与 MAC，保留设备原值和顺序。SEL 必须读完所有分页。BIOS 和 PSU 写入仅提交一次，检查异步任务并回读目标值。

BCM 实际库存覆盖 254 台已识别节点。批量风扇与 PSU 各有 253 台通过完整性检查。
HGX169 的 6 个风扇读数都标为 Absent，HGX613 的 BMC 只报告 5 个 PSU；单独复测结果一致。
这两台分别列为风扇及 PSU 验收未完成。

#### HGX 直读覆盖表

[历史实机记录](HARDWARE-VALIDATION.md#hgx-直读覆盖表).

### 直读验收后的 Redfish 归档

验收机负责采集。每次新增或重新验收固定端点时，在同一次流程里做只读 GET 快照并核对覆盖。
以厂商、设备角色、平台、代际、BMC 实报型号、BMC 固件版本作为独立维度。确认不同布局时再加
布局标识。型号字符串相同、同一厂商或同一代际都不足以共用认证。布局相同可复用采集逻辑，
仍须分别保留实机证据。型号、代际、固件或布局变更时重新采集。

文件名用 `<oem>-<platform>-<generation>-<model>-bmc-<version>-<yyyymmdd>.redfish.json.gz`。
计算节点可省略默认角色，其他设备在文件名加角色。有多个布局时加布局后缀。私有清单保存完整
原始字段、来源节点、时间、nodetools 提交、文件校验值和相关用例。文件名仅用于定位，身份和
配置以清单为准。原始采集、带现场标识的清单、现场 inventory 和凭据保存在受限目录。

每个通过实机验收的机型、代际、固件及布局组合，都要把审查过的脱敏主归档
`*.redfish.json.gz` 随验收改动提交并推送到 GitHub。统一存放在
`docs/hardware/<vendor>/<generic|hgx|nvl>/<model>/[<role>/]redfish-archives/`。各 redfish-archives/`MANIFEST.json` 使用 schema 2，
只索引厂商、角色、型号、固件及子清单路径。详细记录按型号拆到
`manifests/<role>/<model>.json`，同型号的固件、采集范围、缺口和回放放在一起。
子清单的 `samples[].file` 相对各自 redfish-archives 目录。同目录的 `SHA256SUMS` 覆盖总索引、
全部子清单和压缩归档。新增证据时同步更新这三部分，见
[归档目录说明](hardware/README.md)。
推送前复查归档内的现场标识和凭据，验证校验和并运行对应的离线回放。
现有示例见 [HGX B300 归档清单](hardware/MANIFEST.json)。

验收流程先以 `redfish dump --path` 优先收集正常路径，再检查关键 URI（含查询和分页）的
HTTP 状态和响应。宽扫不全时补采，明确哪些资源未采、返回非 2xx、超时或被排除。
`redfish dump` 不采 Account/Session 类资源、TaskService 或事件 Entries；按需另留受限证据。
保留零值、空集合、缺字段、告警和分页链。压缩为 gzip 并写 SHA-256，确认可解压并试跑离线回放。
用可审查的小型脱敏 fixture 断言正常、缺页和回退的生产请求顺序，参见 `certified-reads.json`。
常规 `redfish replay` 可检查解析结果。传感器验收须加 `--expect-rows` 并按顺序重复
`--expect-path`。严格模式沿生产 Runner 选路，只替换离线传输；读数数量、GET 顺序或成功响应
不符合就退出非零。可直接读取 `.json.gz`。预期值来自同机型、同代际、同固件的实机记录。
`nodemon` 回放一次温度与功率采样。归档未配置 `system_model` 时，可用 `--system-model` 指定同固件验收记录中的主机型号，按该机型走直读。

截至 2026-12-16，SMC/KAYTUS HGX B300 六组固件/BIOS 布局已各具备 22 项适用只读回放和 opt 预览，原 MAC 缺口及 2.03.ee、01.12.05.00 缺失固件资料已补齐，见[实测记录](HARDWARE-VALIDATION.md)。`replay_gaps`、`missing_archives`、`missing_firmware` 继续表示各机型清单中的实际缺口，不是固定的待采列表。只读证据不关闭设备故障、默认超时、写操作或控制台验收缺口。

从验收程序读取已实机确认的组合并逐个触发采集，同一组合的有效快照可复用。
设备下线前补缺时，按清单的缺失路径定向采集。缺失关键端点时保留部分归档并明确缺口。


下面以一台已核验的计算节点为例。实际验收按用例补全 `--path`、核对覆盖并保存清单。

```bash
umask 077
archive=$(mktemp -d "$HOME/nodetools-redfish.XXXXXXXXXX")
file="$archive/aivres-kaytus-hgx-b300-kr9288-x3-a0-f0-01-bmc-2.03.ef-$(date +%Y%m%d).redfish.json"
./nodetools redfish dump HGX390 -i inventory.ini --workers 2 --seconds 34 \
  --path /redfish/v1/Chassis/1/Thermal --path /redfish/v1/Chassis/1/Power -o "$file"
./nodetools redfish replay "$file" nodepsu --details --expect-rows 8 --expect-path /redfish/v1/Chassis/1/Power
gzip -n -- "$file"
(cd "$archive" && sha256sum -- *.gz > SHA256SUMS && sha256sum -c SHA256SUMS)
```


根 `hardware/MANIFEST.json` 使用 schema 3 定位全部机型/角色索引；各 `redfish-archives/MANIFEST.json` 保留 schema 2。BIOS 资料与同机型/角色 Redfish 资料并列，布局详见[资料说明](hardware/README.md)。

## 8. 代码风格与提交约定

### 命令行简化与传感器精度

新增选项必须解决明确的使用需求。统一规范取代旧行为时，直接更新实现、帮助、文档和测试，说明对调用者的影响。不得仅为兼容旧行为增加参数、包装层、重复实现或并行输出分支。厂商差异由适配器处理，相同功能遵循同一用户接口。

传感器的默认文本、详情和 CSV 共用 report.sensor_text，按十进制四舍五入。功耗（W）、温度（°C）、风扇转速（RPM）和百分比取整数，电压（V）和电流（A）固定一位小数。缺失值显示 NA，保留真实零值。只在显示时取整。JSON 保留采集精度，阈值、健康状态和计算使用未取整的数值。修改公共行为后，用所有适用厂商和角色的快照验证最终输出。

### 命令必须保持精简

- 日常流程使用少量位置参数和有用的默认值。标准形式为 `命令 节点 [动作]`；默认动作是只读查询，不要求重复输入 `status`。
- 文件转换直接接收输入和可选输出。库存统一使用 `nodetools inventory import HOSTS_LIST PASSWD_FILE [INVENTORY] --oem OEM --platform PLATFORM`，默认创建或合并 `inventory.ini`；禁止重新引入导入专用的 `-i`、`--apply`、`--from` 等重复参数，不要求先 touch 文件。
- `inventory show [INVENTORY]` 直接查看文件。只保留一个导入入口 import，不新增或恢复重复的 init。
- 普通帮助突出节点、动作和常用选项。重试、日志、配置文件和估算系数等技术参数放入 `--help-full`，避免把内部实现变成操作步骤。
- 新增选项前，先确认是否可用默认值、已有参数或位置参数表达；不得为一次常规操作增加无实际意义的确认参数。设备写操作继续保留实际需要的目标和安全校验。
- Bash 补全必须随命令同步维护，覆盖子命令、动作、选项、文件和库存节点；复用真实解析器。补全过程只读本地定义和库存，不访问设备、不输出凭据。
- 帮助示例优先展示最短可运行命令；新增或调整入口时同步更新中英文手册、模板、补全与实际 CLI 回归。

本轮梳理：`nodepower NODE`、`nodefan NODE`、`nodetemp NODE`、`nodebmc NODE` 和
`nodefw NODE` 均已有默认查询；无需新增同义命令或重复指定默认动作。
风扇配置文件、监控估算系数、SOL 日志与重连选项归入完整帮助。
补全安装用 `nodetools completion install`，当前 Bash 按安装输出 source 一次；
新登录 Bash 通过 `~/.profile` 加载。


通用操作按任务组织示例。厂商或机型的协议、操作顺序或恢复步骤有差异时，按厂商和机型分组。示例使用 smc01、dell01 等可识别的节点名。中英文共用命令，厂商维护自己的说明。 示例区仅小节标题顶格。命令和说明均缩进两格，说明以 # 开头。一般说明放在命令后，执行条件和风险提示放在对应操作前。

新增机型时，对照已确认的 Shell 流程、适配器和验证记录，核对默认查询、协议、认证、预览、实际操作及恢复条件。将示例放在对应厂商包的 HELP_EXAMPLES 中，在 OEM 入口登记。每组使用一个标题和一组有序行，命令写一次，操作提示使用英文和中文组成的二元组。公共层只负责展示。

以 nodevm 为例，Aivres 弹出镜像需要原始 NFS URL，全部弹出后再卸载共享。Compal 弹出失败时才使用 stop。相同操作名在其他机型上可能关闭整个服务。帮助测试只解析命令，实机验证范围单独记录。

帮助布局统一为“简介 → 参数 → 示例”，以 `nodebios` 为准。
示例放在帮助末尾的 `epilog`，不得混入 `description`；保留原有用法和操作说明。
普通、完整及中文帮助保持同一顺序；高级示例合入同一个示例区，不重复标题。
`tests/test_help_examples.py` 自动遍历公开命令和子命令检查布局、示例可见性与参数解析。


### 命令顺序与调试（硬性要求）

设备命令统一为 `程序 节点 [资源] [动作] [参数]`，默认动作必须只读。
示例：`nodefw NODE`、`nodefw -x NODE show`、`nodeos NODE bmc listuser`。
帮助和示例统一使用节点在前的写法。
所有公开命令及独立解析的子命令都必须支持 `-x/--debug` 并传给实际执行。
嵌套解析器不得覆盖外层调试状态。Redfish 调试须含可复现 curl、准确 URI 和 HTTP 状态。
自动测试验证命令树参数、帮助示例和真实执行的 stderr，独立入口不豁免。

调试覆盖必须遍历完整公开解析器目录，包括独立审计模块、交换机包装命令及 `gen_*` 脚本；
不得退化为只枚举几个主入口。新增入口必须被目录自动发现并接受同样检查。
测试实际执行的调试输出，不能仅断言参数存在。调试写入 stderr，不污染 JSON/JSONL/CSV。
审计工具必须复用 `commands.context._apply_defaults`，继承 inventory 的请求及节点超时，并允许显式覆盖；
不得另行硬编码短超时。BMC 的用户及密码覆盖只用于 BMC，不能传入 NVOS SSH；
OS 凭据单独解析。OS 密码和凭据模板正文不得出现在调试输出中。

适配器可用 `firmware_page_size` 指定固件分页策略，未声明时保留原行为。
SMC GB300 NVL 直接展开；HGX 保留每页 16 项。展开仍校验声明数量、重复成员和分页链。
固件认证通过真实 `firmware_cli.main` 入口，仅替换传输，并纳入型号归档回放。
GB NVL / 70.02.02.01 已实测：3 GET，31 固件组件加 BIOS/BMC 共 33 行。
对应 URI 已在同型号同固件主归档中，复用有效归档；写功能和批量认证另行验收。


- 每个公开命令及有独立参数的子命令都要在 `--help` 提供实际可用的典型示例。
  优先给出使用默认参数的常用查询及节点范围写法。写操作有预览或预检时，也给出对应示例。
  改参数时同步修正示例，并检查常见错参是否提示具体命令的正确写法。
- 帮助验收由 `tests/test_help_examples.py` 自动检查公开命令树、独立入口和辅助脚本，
  校验示例存在且能被实际参数解析器接受；只解析，不执行设备操作。
  新增带独立参数的动作必须同步补充本命令帮助，覆盖默认查询、预览或预检及执行方式；
  README 或独立使用文档不能代替命令帮助。动作覆盖也要断言，不能只检查 Examples 字样。
- 只用标准库 + `requests`，不引入额外依赖（保持 `pip install .` 轻量）。
- 不加无关注释；命名跟现有文件保持一致；新逻辑放到对应分层，不堆进 `cli.py`。
- 提交前，在项目虚拟环境里跑完 `python -m pytest -q`。改接口时附真机冒烟证据。
- 默认在每项独立修改验证通过后自动提交并推送到当前分支的上游，随后核对远端提交 ID。用户另有指示时按其要求执行。
- 提交前核对暂存差异，只包含该项修改及配套测试、文档和证据。测试失败或发现对其他机型、用户的影响时，先通知维护者，说明范围和处理建议。推送失败时保留本地提交并报告原因。
- 提交信息用英文、祈使句、说明"为什么"。
- 作者统一为 `junli-nv <junliz@nvidia.com>`（已写入 `pyproject.toml` 的
  `authors`，并用作 git 提交身份）；不要用其他人的姓名/邮箱署名。
- 真实 `inventory.ini` / `hosts.list` 不入库（已在 `.gitignore`）；不要提交口令。

## 9. 已知限制与后续 TODO

- HGX B200/B300 使用 `node*` 命令，按 OEM 和实际机型补齐只读验收。
  Supermicro 和 Aivres 的传感器实测见上表。
- KR9288（BMC 2.03.ef）已验证持久 PXE 顺序。交换两个网络 BBS 项后，
  待生效设置和上电后的当前 BIOS 顺序均匹配，启动组优先级未变。
  KR9288 适配器仍拒绝 AUX reseat，等待厂商确认该机型的 AUX 接口。
- NVL 导入时 `Switch`、`NVSwitch`、`NVLSwitch` 均映射为 `nvswitch`，不根据主机名推断角色。
- 角色命令会把跨角色的选择结果过滤掉并在 stderr 提示；`nodelist`/`nodeping` 不限定
  角色，覆盖全部。`nodeping` 与旧脚本一致，用单包 flood 探测
  （`ping -M do -f -c 1 -W <t> -w <t>`），需要与旧脚本相同的权限（root），因此会
  像旧脚本一样产生瞬时突发流量。无 BMC 地址的主机按 `No BMC IP found` 归类
  （`--long` 时逐台显示）。
- 待开发功能包括结果落库与告警、其余命令的结构化输出。
- 以下四项不纳入开发计划，不再作为待办跟踪：`nodesensors`（Redfish MetricReports 遥测）、`nodecable`（SSH 线缆检查）、`nodeflapping`（SSH 链路抖动检查）、`nodemon.ipmi`（IPMI 监控）。
- 信息对象的 `clear`（清日志）与 `reseat` 等动作因旧脚本本身依赖外部工具
  （`onecli`、`racadm`）或返回体为空，输出细节未逐一比对；改动前回读旧脚本。

- `spxswhc` 和 `spxswmon` 仍待实机验证。
- 对照 Q3400 的 `nv show platform environment psu` 原始表头核对第 4 列的含义和单位。当前 `PSU-Status` 输出数值，不能据此判定电源健康状态。

## 接入固件升级适配器

`nodefw show` 和 `nodefw status` 复用 `subjects/firmware.py` 的标准 Redfish 查询。
需要为某个厂商新增固件升级支持时，在对应平台的 OEM 目录实现适配器，在 `firmware_cli.ADAPTERS` 中登记
验证过的系统型号。适配器负责匹配硬件与固件包、校验版本和组件、核对电源和任务状态，
并返回实际提交结果。`check` 与 `update` 共用预检，只有 `update` 执行写入。

### 风扇与 PSU 的成对及批量验收（硬性条件）

PSU 和风扇用于集群大批量读取。对用户提供的每种验收机器和固件，
必须同时核对风扇、PSU：固定接口、完整物理读数、单位、零值、告警和回退。
单台单项成功不能作为机型适配完成的依据。

必须按实际选择器和请求并发执行自动批量验收；用户请求 --jobs 200 时，
应验证这一并发，不能静默降低并发或增大超时来掩盖问题。
逐台核算选中数量、成功及失败、读数完整性、请求数、耗时和进程资源使用，
验证慢节点隔离、排队后的执行预算及连接关闭。逐台增量保存结果。
支持的能力存在缺项或批量失败时，禁止宣布适配完成。
硬件不存在或 BMC 未提供的能力必须附实机证据并明确列为不支持。

### NVSwitch 风扇范围

当前不提供 NVSwitch 风扇命令，常规只读审计也不执行风扇探测。
已测 N5500_LD（BMC 88.0002.1962）的风扇集合为空，NVOS 不支持 fan 查询；
这不计为风扇读取成功，也不推断所有其他机型均无风扇。
保留 compute tray 风扇，以及 Lite-On powershelf 实际返回的 PSU 模块内置风扇。
其他 NVSwitch 机型只有取得独立实机证据后才考虑加入。

### Shared OS SSH for BMC user management

`nodeos HOSTS bmc COMMAND` reuses the existing NVOS SSH implementation through
transport/ssh.py, adding stdin payload support without changing existing
NVOS telemetry calls. Local-IPMI account operations are shared; SOL is
compute-only. Keep this flow independent of BMC root authentication.
Usage, tests and hardware validation limits: [BMC-USERS.md](BMC-USERS.md).

### 2026-11-28 SMC GB300 归档与批量复核

[历史实机记录](HARDWARE-VALIDATION.md#2026-11-28-smc-gb300-归档与批量复核).

### generic 平台

传统服务器放在 `oem/vendors/<vendor>/generic/`，按实报型号及已注册代际选择。
`inventory platforms` 区分适配代码与实机验证；同步 `support-evidence.json`，
并运行 `tests/test_support_catalog.py`。型号含空格时使用组变量。

HPE 复用固定读取和 PSU 解析，通过 `psu_legacy_power_field`、
`psu_reading_field` 区分输出瓦数，默认输入瓦数契约不变。
`psu_scoped_fallback` 拒绝残缺集合；`inlet_thermal_id` 排除 PSU 下游进风。
`delete_bmc_user` 仅在本地 IPMI 撤权后执行；iLO 的权限布尔值不可靠，
必须读回账户不存在才完成删除。`bmc_user_auto_sol=False` 保留 SOL 独立验证。
GET 断连最多重试一次且遵守原 deadline；DELETE 不重试，仅核实结果。
详见英文对应小节及 SUPPORTED_PLATFORMS.md 的实机边界。

### 新机型接入统一检查表

每次新增机型或固件复核，逐项填写[新机型接入检查表](NEW-MODEL-CHECKLIST.md)。风扇控制、RemoteMedia、BIOS/SPEC CPU、MAC 查询和启动顺序/设置均为独立必查项；记录证据和缺口，检查范围不代表写入授权。

可复制的[空白核查模板](templates/new-model-onboarding.md)包含能力矩阵、逐项步骤、证据、恢复与缺口字段。仅维护模板时不创建具体设备报告。

DL380 Gen11 的只读适配复用 iLO 的解析逻辑，机型和代际须精确匹配，
不能继承 DL325 的样本认证。`fan_scoped_fallback` 在固定风扇集合上重新执行
同一完整性校验，避免通用旧接口回退丢掉资源身份/单位校验。
严格回放新增 VirtualMedia 状态和启动顺序只读入口；不开放写入回放。
现有型号的默认请求路径和写传输契约保持不变。

DL380 Gen11 RemoteMedia 在同一 iLO 6 v1.80 上分别完成 HTTP 与 HTTPS
挂载/回读/弹出/回读，并由主机识别测试卷标。HPE 可用 HTTP 200 的
`error` 外形封装 `Base.*.Success`；只接受明确成功消息，再核对最终状态。
`ResetInProgress`、混合失败和未知消息不能当作成功。写入不自动重试，
占用槽不替换，弹出必须匹配镜像 URL；其他型号的响应处理不变。

DL380 Gen11 的风扇控制在 `ThermalSubsystem` 上保留 ETag，读取实际
6 路风扇验证 max/auto。此固件冷却模式变更会重置 iLO，主机不重启；
状态改变前须有至少 180 秒剩余预算，示例显式使用 `--node-timeout 210`。
`ResetInProgress` 只视为待确认；响应丢失后不重发 PATCH，仅在原 deadline
内建立新连接读回。认证拒绝立即失败，缺读数或未达到目标不报成功。
真实 max/auto、恢复与响应证据位于该型号清单的 `write_validation`；
先前短预算失败保留为失败，不能用后续成功改写。物理集群规模仍未验证。

### 机型入口与 RemoteMedia 准备检查

以下保留既有实现和历史审计说明；当前目录及后续迁移按 [整改计划](BMC-ADAPTATION-PLAN.md) 执行。


每个明确注册的机型/代际使用独立适配器类，公共命令接口一致。具体机型不得继承另一个具体机型来取得能力；厂商协议、传输和流程抽到公共基类/辅助函数。机型分别声明端点、布局、控制能力和证据。厂商级历史回退不是机型认证，不因新建类而获得认证。

`nodevm mount/insert` 的公共入口先调用 `vm_prepare(device, options)`，成功后才执行厂商的挂载步骤。原有步骤列表无法为没有 `enable` 动作的厂商表达准备条件，因此增加此钩子；公共层不选择厂商接口。AMI 按 RMediaStatus 检查，Disabled 才开启并回读；Lenovo NVL 保留其任务和槽位等待；HPE DL380 按 NetworkProtocol.VirtualMedia.ProtocolEnabled 检查并按需 PATCH、回读；Dell 使用 racadm get/set/get。SMC/Wistron 验证实时槽位和 InsertMedia 声明，Aivres 验证 VMMService 后保留 RemoteMount→Insert；这些适配器没有声明独立服务开关，不得猜测 AMI/HPE 开启接口。缺少可确认的就绪状态则停止。

开启是全局服务配置变更，挂载后保持开启；status/eject 不开启。未知状态、开启失败或回读不符不得继续插入，也不自动重试写入、修改启动项或重启主机。新机型必须验证已开启免写、关闭后自动开启、失败阻断，以及原配置恢复。除另附实机证据的机型外，其他厂商此次仅有自动回归，不能声称实机认证。

本次继承审计覆盖全部 OEM 类及注册表：DL325/DL380 改为并列 HpeIlo；Kaytus/Aivres、SMC 通用/B300、Wistron 通用/GB300 改为公共协议基类下的并列入口；HPE NVL GB200/GB300 拆为各自入口。DGX B200 和 B300 使用独立机型模块，共用 DgxBlackwell。B200 保留历史未复核范围。本次风扇和 PSU 证据仅覆盖 DGXB300、BMC 01.01.44。可选的 psu_read 同时校验槽位和 Metrics 身份，返回 None 时由原采集器处理。DeltaPowerShelf、SmcNvl 等厂商/角色回退可作协议父类，其存在不代表未知型号已验证。

仅 DGX B300 使用此规则。优先读取 PSU 原生 Health，缺失时在 PowerSupplies 二级展开后按设备顺序（合计 25 次 GET，展开未含读数时回退到独立 Metrics）逐槽读取 STATUS_PSU<n> 和 PWR_PSU<n>。OK 表示实测在位码 1 且输出功率传感器启用并健康，保留 Warning 和 Critical，证据不足显示 Unknown。不得用冗余组状态代替单模块健康。

HPE DL380/iLO 6 v1.80 实测：开关 PATCH 返回 InterfaceDisabledResetRequired/ResetRequired，标志值不是已生效证明；SomePendingReset 即使开关为 true 也阻断。挂载命令不自动重置 iLO。测试单独 GracefulRestart 管理器后确认 Current，再完成 HTTP/HTTPS mount→主机 NODETOOLS_TEST→eject；每次已开启挂载为 10 GET + 1 POST。原开关已恢复 true、两槽为空，主机 Boot/PowerState 一致。证据见 tests/fixtures/hpe_dl380_vm_readiness.json 及模型 manifest 的 virtual_media_readiness_validation。

[HPE 官方字段定义](https://servermanagementportal.ext.hpe.com/docs/redfishservices/ilos/ilo6/ilo6_179/ilo6_manager_resourcedefns179)：`VirtualMedia.ProtocolEnabled`, `Oem.Hpe.ConfigurationSettings`.


### GB300 已验证产品与三角色基线

[NVL validation history / 历史验证范围](NVL-VALIDATION.md).


### 按功能确定资料范围，避免盲目采集

采集目的是支持本次功能开发、故障判断和可重复验证。**“完整”指所需范围覆盖完整，不是遍历整个 Redfish 树。** 不以接口数量、文件大小或所有资源均返回成功衡量交付质量。

- **先检查已有资料是否够用。** 若任务只是用最新代码在真机复测，沿用已完成的离线验证和匹配资料，直接执行相关只读命令；只有确认存在影响本次功能验证的遗漏，才定向补采。不得把真机复测自行扩大为重新归档、重新认证或全量采集。

- 采集前列出“待验证功能 → 所需资源/字段 → 验证方法”，结合实际 OEM、型号、CPU、BMC/BIOS 固件和布局确定范围。复用匹配的已有资料，只补实际缺口。
- 例如 BIOS 配置需要当前值、待生效值、相关 Attribute Registry、类型/允许值、系统及 CPU 身份；风扇、电源、温度等需要正常命令实际依赖的资源、查询参数及相关分页。仅收集有明确用途的依赖。
- 禁止无目的递归整棵 Redfish 树；无关日志、历史任务、遥测、重复展开和其他子系统不默认纳入。不得为了补齐无关接口反复延长预算、重试或扩大归档。全量诊断仅在任务确实需要时使用，并先说明用途及范围。
- 范围内应覆盖正常命令所需 URI、查询变体、成员、分页及注册表链接。`--path` 指定的必需资源不得静默遗漏。检查声明数量与实际成员，但不能把无关集合的缺口升级为本次任务的阻塞。
- 区分代码漏采与设备限制：链接/分页/导出代码遗漏应修复并增加回归；接口不支持、固件报错、权限限制或合理重试后仍不可达时，保存失败证据，说明受影响功能及未验证结论。允许交付明确标注缺口的资料，不得冒称完整备份或完成相关验收。
- 预算耗尽、文件已保存或部分回放通过，均不能证明所需范围完整。记录采集范围、排除项、缺失/失败路径、HTTP 状态和停止原因；重试应有边界，避免无效消耗时间、BMC 负载与存储。
- 入库只保留有复用价值的脱敏资料、范围清单、校验和及可执行回放；来源、原始响应和敏感内容保留于受限记录。归档与相应代码、文档、测试一起提交推送，不把本应本次解决的漏采反复留给用户。

## nodemon 五项批量巡检与 SMC 实机验证

XE9780 默认四次 GET，输出八列 CSV。`--psu-policy` 增加两次 GET，追加 PSU_MODE、PSU_HEALTH 和 PSU_STATE。

`System.Embedded.1/Sensors/InletTemp`, `System.Embedded.1/Sensors/SystemBoardPwrConsumption`, `HGX_Chassis_0/Sensors/HGX_Chassis_0_TotalGPU_Power_0`, `System.Embedded.1/ThermalSubsystem/Fans?$expand=*($levels=1)`

所有厂商统一使用八列 CSV。修改采集或输出后，必须通过 tests/test_published_redfish_archives.py 对每份 compute 快照运行 nodemon CLI，核对表头、五项整数或 NA、退出码和错误输出。不得按 layout 或已有认证过滤。Wistron GB300 固件 01.05.26.0305 使用四次 GET，依次读取进风、整机、GPU 总功耗和展开的 16 路风扇。JSON 和严格回放保留 HSC 分路数据。

入口沿用 `nodemon`。采集逻辑见 `nodetools_runtime/caps/tray_monitor.py`，CSV 见 `TrayCSV`。按清单 `oem`、`platform`、`gpu` 匹配 HGX，按 `platform=nvl gpu=gb300 oem=smc role=compute` 匹配 NVL。每个采样周期只读下列固定资源，前缀为 `/redfish/v1/Chassis/`。不遍历、不运行时切换功率来源。

| 机型 | 相对路径 | 指标来源 |
|---|---|---|
| Kaytus KR9288-X3-A0-F0-01 | `1/ThresholdSensors` | `Inlet_Temp`、`Total_Power`、`GPU_Total_Power`、40 路 `FAN0_F_Speed` 至 `FAN19_R_Speed` |
| SMC SYS-822GS-NBRT | `1/Thermal`, `1/Power`, `HGX_Chassis_0/Sensors/HGX_Chassis_0_TotalGPU_Power_0` | B200: 5 RPM groups; measured total GPU watts / 实测 GPU 总功耗 |
| SMC SYS-822GS-NB3RT | `1/Thermal`, `1/Power`, `HGX_Chassis_0/Sensors/HGX_Chassis_0_TotalGPU_Power_0` | B300: 6 RPM groups; measured total GPU watts / 实测总 GPU 功耗 |
| SMC NVL GB300 | `Chassis_0/Sensors?$expand=.`、`HGX_Chassis_0/Sensors/HGX_Chassis_0_TotalGPU_Power_0` | 前部 IO 温度、TotalHSC、16 路 RPM、GPU 总功率 |

`INLET_C` 固定使用机箱入风或已验证的近似点。`POWER_W` 优先整机，其次完整 PSU 输入之和，最后才是明确标注的 GPU 总和。每个机型只选一种。`GPU_W` 单列，只统计 GPU，避免重复加显存功率。`FAN_MIN/FAN_MAX` 仅按有效 RPM 取极值，保留 0，排除百分比和缺失项。五项读数缺失时对应列显示 NA，保留其他有效值，不单独打印缺值或数量提示，不因此判采样失败。

### SMC HGX GPU_W 验证范围

SMC B300 和 B200 分别按已验证的固件范围支持 GPU 总功耗。B200（SYS-822GS-NBRT，BMC 01.07.07.00）通过 `HGX_Chassis_0_TotalGPU_Power_0` 读取总功耗，每次监控采样共发出三次 GET。操作系统板卡功耗与 BMC 读数采集时间不同，负载变化下的准确性尚未验证。

1. 新固件先用 `./nodemon HOST --json` 核对读数和现有快照。仅补采缺失的资源，保留各资源的采集时间。
2. 在空闲和稳定负载下分别对照同一时间窗内全部 GPU 的板卡功耗之和，核对单位、卡数和采样周期。
3. 在 `nodetools_runtime/oem/vendors/smc/monitor.py` 维护传感器路径。更新脱敏样本、请求数、耗时和 `docs/certified-reads.json`，分别记录回放和实机结果。

标准机箱选择保留五项指标。单项读数缺失或无效时显示 `NA`，采样继续，不额外输出缺值提示。

## 只读证据维护

同一厂商、角色、机型、固件和资源布局保留一份最完整的快照。不同故障状态单独留样。替换前核对资源路径和成功响应，保留各资源采集时间，在 previous_capture 记录旧版 Git 提交号、文件名和 SHA256。NVOS 样本归入交换托盘角色目录。实机关键结论写入 HARDWARE-VALIDATION.md。日期作为元数据，不按次新建目录或独立统计文件。

公共读取变更后运行 python3 -m pytest -q tests/test_read_audit_replay.py tests/test_published_redfish_archives.py。按角色枚举所有适用命令和样本，不按厂商注册或已有认证筛选。逐机型核对 offline_reads 中的行数和缺口，这些回归预期不授予认证。实测用例写入 read_audit，每份计算节点样本都要记录 monitor_csv 预期值。公开快照不含私有日志和任务。缺口须有匹配证据才能关闭。

## Dell PowerEdge XE9780

回放两个 BlueField 端口和四组 BIOS PXE 属性。按组件类别与版本核对当前固件，槽位数量单独核验。仅用空闲槽和非启动镜像测试虚拟介质，卸载前核对镜像身份，结束后复查双槽。串口主机输出和释放证据与永久内核配置分别记录。

双系统发现优先选择主机和 iDRAC，保留显式指定的资源。固定路径和耗时操作预算由机型适配器提供，站点或命令行显式超时优先。风扇写入遇到 412 时重新读取偏移和散热配置，发现并发变更则停止。用 `tests/test_xe9780_reads.py` 检查标准快照、请求数量和延迟生效。

bf3-status 是独立只读动作，保留 bf3 预设原语义。PSU 策略由适配器按需读取，默认监控请求数不变。

### OEM 选路与 XE9780 任务

公共 CLI 只校验参数并沿用两阶段 Plan 执行器。OEM 注册表负责分派发现策略、监控读取器和快照补采路径。KAYTUS 与 Supermicro 各自解析布局和传感器。多家共用的 AMI 介质就绪和启用逻辑由 AMI 模块维护。改变选路后运行 test_tray_monitor、test_direct_read_contract 和 test_published_redfish_archives。

XE9780 使用 Deferred 和 ETag 暂存顺序，即使 HTTP 200 也必须核对完整回读。只有独立 apply 动作通过 BIOS.Setup.1-1 创建任务，不发重启。遇到活动任务、未确认的顺序差异或预设以外的属性值时停止。创建任务和重启生效分别取证。

Aivres/KAYTUS KR9288 2.03.ee/ef 的 nodevm 只读状态在 VMMService 不可用时，按已验证的固定 VirtualMedia 集合返回槽位，保留服务不可用提示和 NA 插入状态。仅接受匹配 Id 的已知缺斜杠 URI 别名；不能据此绕过挂载准备。SMC 详细清单默认预算及本次范围见 HARDWARE-VALIDATION.md 的 2026-12-16 记录。快照允许显式 /redfish/v1/Registries/ 与 /registries/ 及本地 Location.Uri，不增加默认全树探测。

### SMC HGX B200 固定读取

`smc/hgx/b200.py` 独立承载 SYS-822GS-NBRT 的已验证布局，不继承 B300 具体机型。
`oem=smc platform=hgx gpu=b200` 直接选择主机 System/Manager/Chassis 1，
GPU 清单读取 HGX_Baseboard_0。温度使用主机 Thermal，保留零值和 Absent。
详细清单复用公共集合完整性检查和四路动态并发，保持现场默认超时。
其 Chassis 集合请求用于完整枚举组件，不属于无关启动发现。

主机、BMC 维护日志和 HGX 子控 EventLog 分别读取独立服务，不把主机日志冒充子控日志。
MAC 保留原六字段和全部接口顺序，追加 model/slot/port/pci/source；
位置来自 Controllers 的 PartLocation，B/D/F 仅按同 MAC 的明确启动项补齐，
不补猜 PCI 域号。历史样例通过 previous_capture 保留文件、提交和 SHA256。

B200 补验：监控固定 3 GET，GPU 功耗来自 HMC 总量传感器；固件清单固定路径含分页共 7 GET。OS PCI/永久 MAC 补充证据与 BMC 输出分开。BIOS/PXE 暂存恢复、SOL 和介质失败边界见[机型说明](hardware/smc/hgx/sys-822gs-nbrt/README.md)。

### 具体机型模块一致性

按标准 v1.7 的 ARCH-01，新增或拆分机型前检查同一厂商/平台的全部具体机型注册。
独立模块可以是 b200.py/b300.py，也可以沿用 models/<model>.py；共用机制留在公共层。
SMC B200/B300 分别位于 smc/hgx/b200.py、b300.py，共同继承 models.SmcRedfish。
迁移只更新类的归属、注册和活动认证路径，不保留旧类转导，不扩大实机认证。
自动检查会拦截新增公共文件机型、部分拆分及一个独立模块内的多个具体机型类。
HPE Generic 的 DL325、DL380 和 KAYTUS/Aivres 的 KR9288 已按产品独立建模。NVL 按机型和角色检查。
运行 `python -m pytest -q tests/test_model_module_layout.py tests/test_vendor_layout.py`
后再运行全套测试；代码检查不会在后台自动重写其他厂商实现。

SMC HGX 的模块归属还包括行为：B300 的 BIOS base 暂存和 BIOS Setup 启动模式位于
`smc/hgx/b300.py`，公共 `SmcRedfish` 不再按 B300 型号分支。
两款机型共用 MAC 的主机/BMC 接口枚举、分页及基础六字段格式化；
B200 仅通过 `_mac_inventory`、`_mac_row` 补充已有网卡关联和输出字段。
保留 B200 的日志、槽位及 PCI 解析差异，B300 不增加关联查询或附加列。
审查文件布局时同时检查行为归属，独立文件本身不代表整理完成。
本次以五份已有 SMC HGX 归档对照迁移前后的完整 MAC 输出和请求序列，
并回归 BIOS 暂存、幂等及不重启语义；不新增实机或控制能力认证。

B300 专用 BIOS 基线保留实际型号校验，`gpu` 只提供选路提示；仅有提示时仍沿用原有默认路径。BIOS Setup 回归使用现行 `gpu=b300` 库存字段，验证一次性 Setup 模式和回读值；库存解析器继续拒绝已退役的 `generation` 字段。

## 稳定的包职责

cli.py 负责分派，commands/ 负责参数与命令执行，core/ 管理清单、调度、时限和产品身份，audit/ 负责只读审计和快照回放，support/ 提供发布所需的支持信息。厂商行为归 oem/vendors/。具体产品身份在 core/products.py 登记，适配器在 oem/__init__.py 绑定。保留历史设备证据。

从[任务流程](templates/procedure.md)选择模板。按实机验证范围维护 docs/certified-reads.json。在仓库根目录生成安装包所需的证据子集及平台表。发布时使用干净的工作目录，避免 build/lib 残留旧模块。

    python -m nodetools_runtime.support.generate
    python -m nodetools_runtime.support.generate --check
    python -m pytest -q

### 架构基线与回归

在 Git 工作区运行以下检查。现有 CI 通过 pytest 自动执行。

    python -m pytest -q tests/test_architecture_contract.py
    CHECK_WHEEL=1 python -m pytest -q

基线文件为 tests/fixtures/architecture-ae00fcb.json。检查 Git 跟踪目录、运行时模块路径、跨层静态导入方向、命令入口、参数和清单解析。厂商目录、硬件归档及测试样本允许扩展。已有命令可以新增兼容的可选参数。新增产品仍须通过 OEM 布局与证据检查。

失败时先定位缺失路径、导入方向、命令或字段。修改基线和检查规则须经维护者确认，记录原因、影响范围、迁移路径与回归结果。基线按获批差异更新，测试只读基线。

跨层改动在 Python 3.8 和 3.12 运行全套测试及干净构建检查。构建环境需安装 pip、setuptools 和 wheel。用相同快照对照改动前后的退出码、输出与请求顺序，逐项说明差异和缺样。离线结果与真机验证分列。

## 批量日志分析

新增机型或改变输出时，核对旧脚本及注释中的过滤规则。按厂商、角色和实际字段更新中英文 Shell 示例，用脱敏日志或快照验证缺项、全批异常、正常波动和采集失败。记录阈值适用范围。bak 只做通用比较。

[批量日志分析](LOG-ANALYSIS.md)

面向首次使用者，按现象、检查命令、结果判读、恢复复核组织操作指南。源码出处和迁移决策写入 OEM-CROSSWALK.md。用 tests/test_field_recipes.py 核对文档示例的实际输出。

### DGX B300 nodevm

DGX B300 虚拟介质写入仅适用于 BMC 01.01.44 和 NFS ISO。历史注册基线保持不变，tests/test_vendor_layout.py 仅对该机型检查新增写入声明。AMI 的 DelayInActionCompletion 仅表示已受理，等待初始化后回读服务与完整槽位。挂载和弹出分别检查任务及实际槽位。保留失败记录，不自动重发写请求。见 tests/test_dgx_b300_vm.py。

### nodeboot IPMI UEFI

`pxe`、`disk` 和 `cdrom` 的 `--mode uefi` 或 `--mode legacy` 优先于自动判断。强制模式统一使用标准后端，包括 Dell 虚拟光驱。IPMI 校验指定的 EFI 位，Redfish 对 `Once` 和 `Continuous` 均校验 `BootSourceOverrideMode`。固件不支持请求模式或回读不一致时报告失败。`bios` 和 `clear` 仅接受自动模式。
自动模式下，IPMI 仅在节点或厂商适配器确认 UEFI 模式时为 `pxe`、`disk`、`cdrom` 添加 `options=efiboot`。Legacy 和未知模式省略该选项。`bios` 统一使用 `chassis bootdev bios`，回读标志为 `80 18`。每次写入成功后，使用 `bootparam get 5` 校验有效位、一次性标志、启动模式和目标。校验失败时，先核查 BMC 状态再重启。实际启动结果以控制台为准。
Redfish 独立使用 `Once` 和 `BiosSetup`。Supermicro SYS-822GS-NB3RT 仅在该请求中额外指定 `BootSourceOverrideMode=Legacy`，保留永久 UEFI 启动配置。
启动模式按节点判定，排除共享扫描模板。回读失败时抛出 `BootUnconfirmed`，防止通过 Redfish 二次写入。Dell XE9780 默认虚拟光驱启动保留 iDRAC 专用路径。

原 BIOS 设置入口只覆盖单个动作。机型通过 ipmi_boot_mode 声明四种 IPMI 目标的模式，两个 IPMI 入口共用 ipmi_once。禁止为此额外探测 Redfish 或从共享扫描模板推断节点模式。回读失败不得触发第二次写入。
