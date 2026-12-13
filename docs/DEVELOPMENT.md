# 开发者文档

> **认证硬门槛：无对应实机样例，不得宣布验收完成。**
> 平台核查首先检查样例。每个新增认证或重新验收的厂商、角色、平台、
> 代际、BMC 实报型号、固件及实际布局组合，均须留存可复核证据。
> 脱敏归档、型号清单、总索引、SHA256SUMS 与可执行回放须随验收改动提交推送；
> 来源节点、采集时间、代码提交及原始证据保存在受限记录中。
> IPMI、NVOS 和写操作须有独立证据，Redfish 快照不能替代。
> missing_archives / replay_gaps 只是未完成项；允许登记缺口的测试通过，
> 不代表样例齐全或认证完成。旧代码可用不等于认证，不得借用其他平台样例。
> 补采、脱敏核查、校验和及回放通过后才能关闭缺口。


本文说明 nodetools 的设计思路、模块职责、扩展方式和验证方法，供后续继续开发。

## 1. 背景与目标

原来排查 GB200/GB300 靠一堆按 OEM 分叉的 shell 脚本（`nodefan.*`、`nodepsu.*`、
`nodemon.*`、`pspower.*` …），同一件事在每家 ODM 下都是另一份文件，维护成本高。
nodetools 把它们收敛成一个 **按角色分前缀** 的命令族，命名沿用旧脚本的约定：

- 命令名 = 前缀 + 对象：**前缀定角色**，**对象定主体**；
  - `node*` → compute tray，`nvsw*` → NVSwitch，`ps*` → power shelf；
  - 对象：`fan` / `psu` / `temp`（传感器）与 `power` / `eventlog` / `inventory`（信息）；
  - 例：`nodepsu`、`pspsu`、`nodepower`、`nvswinventory`。GBXX 三个前缀都要；BXX 只用 `node*`。
- 读取路径做成 **回退阶梯**，一套实现覆盖所有 ODM；
- 设备、凭据、角色、ODM 都从 inventory + 运行时探测得到，不再写死在脚本里。

已实现三组对象：**fan / psu / temp**（传感器，三种角色各一套）、
**power / eventlog / inventory**（信息，三种角色各一套）与
**boot / bootorder / netboot / macs / bios**（启动，仅 compute），结构预留了继续加
对象（BMC 信息、按键/复位、IB/SPX 交换机等）。

> 命令本身输出固定英文；文档才分中英双语。

### 接口知识的来源

各 OEM 的 Redfish 端点、控制命令、sensor 命名不是猜的，来自对现有脚本的通读：

- 顶层 `nodefan/nodepsu/nodesensors/nodemon`、`func.sh`（GB200 常量）、`passwd.sh`；
- powershelf / NVSwitch：`psmon`、`pspsu`、`pspower`、`nvswmon`；
- 各 OEM 模板：`oem/{ami,byd,dell,dgx,gb200,gigabyte,lenovo,smc}/`；
- GB300 变体（Wistron/Gigabyte/SMC/Inventec 的 sensor 名与逐 sensor 路由）：
  `nodefan.Wistron`、`nodemon.Wistron`、`nodemon.v2.Wistron`、`nodemon.ipmi.Wistron`、
  `pspower.Wistron`。

> 改接口前，先回去读对应脚本确认字段，不要凭字段名猜测。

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
stdout，stderr 为空），也不回退查询整组。角色命令用 `cli._role_hosts` 解析：点名了
noderange 则在解析后再按角色过滤（跨角色的主机被跳过并提示）；改用
`--all`/`--group` 时取该角色分组。

## 2. 架构总览

```
nodetools (入口)
  └─ nodetools_runtime.cli
       ├─ arguments.py   解析参数
       ├─ inventory.py   解析/生成 inventory
       ├─ selection.py   选择器 → 主机列表
       ├─ reach.py       BMC ICMP 可达性检查（list/ping 命令用）
       ├─ scan.py        Redfish 端点扫描 + 缓存（唯一的缓存写入者）
       ├─ console.py      nodeconsole：IPMI SOL（legacy 端口 + pty 交互会话）
       ├─ runtime.py     并行引擎：建 Device、跑能力/控制（只读缓存）
       │    ├─ model.py       角色/ODM 读取（odm_for）+ 分类（classify）
       │    ├─ caps/*.py      传感器收集器（回退阶梯）
       │    ├─ subjects/*.py  信息对象（power/eventlog/inventory，逐行输出）
       │    ├─ oem/{hgx,nvl}/*.py       ODM 差异（附加路径 + 控制动作 + 信息覆盖）
       │    └─ transport/*.py Redfish / IPMI / racadm
       └─ report.py      输出格式化（传感器 CSV/汇总 + 信息逐行）
```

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
| `hostlist.py` | 主机名范围展开 | 见第 5 节，带单测 |
| `inventory.py` | inventory 解析 + `hosts.list` 生成器 | 语法见第 5 节 |
| `selection.py` | 选择器解析（组/名字/模式） | 只选你点名的机器，不做关联 |
| `reach.py` | BMC 的 ICMP 可达性检查 | `list`/`ping` 命令用；不涉及凭据 |
| `scan.py` | 探测各集合端点，记录每个 chassis 的能力图 + 设备身份/ODM | **唯一的缓存写入者**；其余命令经 `rung_chassis`/`odm_for` 读 |
| `model.py` | `Device`、`platform_for`、`odm_for` | 根据 BMC 身份和库存覆盖分类 |
| `ladder.py` | "按顺序试，返回第一个非空" | 收集器的核心控制流 |
| `transport/redfish.py` | Redfish `get/get_raw/post/patch` | `verify=False`，连接超时 3s |
| `transport/ipmi.py` | ipmitool 封装，`sdr` / `raw` | 双模式传密码，见第 5 节 |
| `transport/racadm.py` | Dell racadm | 不可用时 `available()` 返回 False |
| `caps/common.py` | Reading 构造、health/speed/num、集合/传感器枚举、`rung_chassis` | 共享工具 |
| `caps/{fan,psu,temp}.py` | 三个传感器能力的回退阶梯 | 见第 4 节 |
| `subjects/common.py` | 信息对象工具：`resource`/`entries`/`log_lines`/`column_t`/`jq`/`post`/`patch` | 逐行输出的共享工具 |
| `subjects/{power,eventlog,inventory}.py` | 三个信息对象的 handler；nvsw 转 ODM 的 `nvswitch_power`、ps 走固定 NVIDIA 路径、compute 转 ODM | 见第 4b 节 |
| `subjects/{boot,bootorder,netboot,macs,bios}.py` | 五个启动对象的 handler（仅 compute），转 `device.odm.<subject>` | 见第 4c 节 |
| `console.py` | `nodeconsole`：`_argv`/`open_one`/`close_all`/`attach`（IPMI SOL，legacy 端口 + pty 交互） | 见第 4d 节 |
| `oem/base.py` | `Oem` 基类（GBXX 参考）+ `power`/`nvswitch_power`/`eventlog`/`firmware_inventory`/`boot`/`bootorder`/`macs`/`bios`/`netboot`/`vm` + `_ipmi_raw` | 端点缺失时 vendor 回退到这里 |
| `oem/{hgx,nvl}/<odm>.py` | 单个 ODM 的控制动作/专用 chassis/信息覆盖 | 读数据主要靠通用阶梯 |
| `runtime.py` | `build_device`（附 scan profile）、`Runner`/`InfoRunner` 并行、`Scanner`、错误隔离 | 每台独立 try/except |
| `report.py` | 传感器行/汇总（按对象选字段顺序）+ 信息逐行（`format_lines`） | 兼容 `grep -v ,OK` |

## 4. 收集阶梯（回退顺序）

每个能力都是"依次尝试，返回第一个有数据的后端"，用 `ladder.first` 实现。
这样即使 ODM 判断错误，只要有一条通用路径通，就能读到数据。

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

- `runtime.InfoRunner` 按平台、OEM、设备角色和代际选择适配器。
- NVSwitch 和 Power Shelf 各自分派。NVIDIA 旧版路径保留在基础适配器里，其他设备按
  Redfish 资源发现。共享 BMC 时可用 `system_id`、`manager_id` 或 `chassis_id` 指定设备。
- Compal NVSwitch 可从 `Systems` 发现 `Systems/Self` 并读取电源状态。旧 `nvswpower.cpl`
  的 `reseat=FullPowerCycle` 是 NVL 接口参考，启用写操作前需按实际机型验收。
- `Oem` 基类就是 **NVIDIA GBXX 参考实现**（旧顶层脚本 + `func.sh`）：
  - `power`：IPMI `power <action>`，失败输出 `N/A`（对应旧脚本 `|| echo 'N/A'`）；
    `reseat` 走 GBXX 辅助电源环（`nodereseat`/`func.sh`）；DGX 覆盖为
    `Chassis/BMC` 的 `AuxPowerCycleForce`，Aivres 覆盖为 IPMI `raw 0x3c 0x28`，
    SMC/Lenovo 各自实现；
  - `nvswitch_power`：旧版 NVIDIA 使用 `Systems/System_0` 的 `ComputerSystem.Reset`，支持 `on/off/cycle`。
  - `eventlog`：默认读 `HGX_Baseboard_0/LogServices/EventLog/Entries`（`[HMC]`），
    `bmc` 走 IPMI `sel list`（`[BMC]`），`clear` 清 `Systems/system`、BMC SEL/EventLog
    与 HGX EventLog；
  - `firmware_inventory`：`UpdateService/FirmwareInventory`，行 `name:Id Version`
    （冒号后**无空格**，对应旧 `query_firmware`）。
- 各 vendor 覆盖**仅在其 HGX x86 脚本不同处**（如 Dell iDRAC Sel、Lenovo
  `PlatformLog`、SMC `Log1`、AMI/GIGABYTE `Managers/1/SEL`、DGX BIOS+HGX），端点缺失
  时回退 `super()`（GBXX 约定）。

改信息对象前，**先回读对应旧脚本**确认端点、字段与分隔符（空格 / 逗号 / tab /
`column -t` 对齐），不要凭字段名猜。`subjects/common.py` 的 `column_t` 近似
`column -t`，`jq`/`jq_out` 近似 `jq`（注意 `jq -r` 与 `jq` 的引号差异，见 SMC/NVSwitch
的 `PowerState` 带引号）。

## 4c. 启动对象（boot / bootorder / netboot / macs / bios）

启动对象**只对 compute tray 有意义**：`config.INFO_SUBJECTS` 里把
`boot/bootorder/netboot/macs/bios/vm` 标为 `("compute",)`，因此只会生成 `node*` 前缀
的命令，`nvsw*`/`ps*` 不生成。输出规则同信息对象（逐行、已带 `<node>: `）。

- **boot** — `nodeboot` 默认调用 IPMI `chassis bootdev`。`--backend redfish` 先确定安全的 Systems 实例，再提交设备公布支持的 `Once` 覆盖。内部适配器仍可使用 `Oem.boot`。Supermicro B300 的 `bios` 需指定 UEFI 并读回单次启动标志。
- **bootorder** — `Oem.bootorder`：`BootOptions?$expand` 取 `Id`/`DisplayName`/
  `UefiDevicePath`，再用 `Systems/<id>` 的 `Boot/BootOrder` 逐项匹配（先按去掉
  `Boot` 前缀的数字 `grep -w`，再退回整串）。基类字段带 JSON 引号（对应 `jq` 不加
  `-r`）；ODM 用 `bootorder_quoted=False` / `bootorder_sep=","` / `bootorder_expand`
  改为裸字段。
- **macs** — `Oem.macs`：从 BootOptions 的 `UefiDevicePath` 里挑出 PXE 项，按旧脚本
  `sed`/`awk` 的字段序取 MAC 与 bus（注意：旧管道实际把 **IPv4 字段**当 macA，因此
  输出里的 "mac" 只有在 `UefiDevicePath` 中 MAC 位于 IPv4 之前时才是真正的 MAC），
  再补 `Managers/<bmc>/EthernetInterfaces` 的 BMC MAC。
- **bios** — `Oem.bios`：`Systems/<id>/Bios` 的 `Attributes` 逐键 `key=value`，
  按厂商 grep 掉噪声键。`base`/`pending` 只在 Lenovo/SMC 有写入路径。
- **netboot** — `subjects.netboot` 只读列出 PXE 项，以有效 MAC 将启动项与
  `boot_nics` 发现的网卡关联。`prefer` 在整批预检通过后更新持久顺序。Supermicro
  使用 `FixedBootOrder` 和 `UEFINetwork`，NVL 使用 BMC 公布的 BootOrder 设置资源
  或系统 `BootOrder`。提交前检查顺序是否变化，提交后回读。旧 `pxe` 走 OEM 动作。
- **vm** — `Oem.vm(device, action, options)`：虚拟媒体（**写操作**）。基类对应
  NVIDIA/AMI：动态发现非 `HGX` 的 `BMC_ID` 与首个 `CD*`/`USB*` 接口，`enable` 走
  `AMIVirtualMedia.EnableRMedia`，`mount`/`eject` 走 `VirtualMedia.InsertMedia`/
  `EjectMedia`；Compal/Netweb/Aivres/SMC/Dell 各自覆写端点与动作集（Dell 走
  `racadm remoteimage`）。`options.image`/`vm_user`/`vm_password` 来自 `nodevm` 的
  位置参数与 `--vm-user`/`--vm-password`（`arguments._add_info_opts` 对 `vm` 追加）。

> 已知偏差（与旧脚本不完全逐字一致）：
> - SMC `nodenetboot` 与 `nodebios base` 的旧脚本**没有** `<node>: ` 前缀，框架会给
>   每行补前缀；
> - Lenovo `nodebios base` 的 pretty JSON 用 `json.dumps(indent=2)` 近似 `jq` 的格式；
> - `nodevm` 的 AMI `EnableRMedia` 在旧脚本里带 `If-None-Match: not_match` 头，当前
>   transport 不支持自定义头（见下）；Aivres `media`/`insert`/`eject` 的原始响应
>   用紧凑 JSON 近似旧脚本直出的 curl body。

> `nodebootorder`/`nodemacs`/`nodebios`/`nodevm status` 是只读；`nodenetboot prefer`/`pxe` 与
> `nodebios base`、`nodevm` 的 `enable`/`mount`/`insert`/`eject`/`umount`/
> `stop` 会**修改** BMC/BIOS。

## 4d. 控制台（nodeconsole）

`nodeconsole --ssh` 用 OpenSSH 连接 BMC 上的串口入口，并沿用单节点和 pty 会话规则。

`nodeconsole` 不在 `SENSOR_COMMANDS`/`INFO_COMMANDS` 里，而是 `arguments` 里的独立
子命令，由 `cli._cmd_console` 直接处理（在 info 命令检查之前派发）。`console.py`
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

规范正文以 [BMC 机型接入与适配标准 v1.3](BMC-ADAPTATION-STANDARD.md) 为准，覆盖新增机型、已有实现整理、公共优化及固件复核。每次按条目使用 [检查表](NEW-MODEL-CHECKLIST.md) 和 [空白模板](templates/new-model-onboarding.md)。实现、自动回归、只读/控制实机及物理批量分别验收；默认核查只读，电源默认仅查状态。厂商实现细节保留在本指南和代码中，不重复维护另一套门槛。

后续新增、整改与重构必须遵循厂商优先组织及[整改计划](BMC-ADAPTATION-PLAN.md)：NVL 按 GB200/GB300 展开三个角色，迁移前后核对覆盖、兼容和全部已有样本回归。

### 已保存 Redfish 样本的用途与验证顺序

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

后续新增、整改与重构必须使用 `vendors/<vendor>/generic|hgx|nvl`：
- `generic`：普通服务器的具体机型；`hgx`：经产品身份确认的 HGX 机型，不能等同于所有 GPU 服务器。
- `nvl`：按 `gb200`、`gb300` 等具体型号组织，每个型号登记 `compute_tray`、`nvswitch_tray`、`powershelf` 三个角色。仅为已实现角色创建执行入口，缺口明确记录，不创建空实现或凭空宣称支持。
- 每个具体机型独立登记并有实现入口，CPU、内存、板卡差异不拆机型；相同协议与流程可以共用，具体机型不得继承另一个具体机型取得能力。
- Delta、Flex、LiteOn、Megmeet 在现有范围内是 powershelf 组件厂商。共用协议可复用，但产品 powershelf 入口必须放在整机厂商的 NVL 具体型号中，不将组件供应商另列为整机。代际和型号仅按已确认资料登记，不一律归为 GB300。
- 整机厂商的 NVL 产品可以通过 powershelf 入口引用有证据的组件实现；分别记录产品归属、组件实际厂商和 BMC 体系。不从计算节点厂商推断供电或交换组件，也不伪造整套产品绑定。共享层可以承载未限定代际的流程，不冒充某个型号已认证。
- 删除厂商目录之外旧的 `oem/generic`、`oem/hgx`、`oem/nvl`，同步迁移内部引用、测试及活动证据索引。不保留旧目录壳、虚拟命名空间或伪造类模块身份。以新标准为准；无额外负担的既有用法可保留，与新标准冲突的旧接口和测试直接整改并说明迁移，不为兼容增加包袱。
- 活动证据类标识只能一一迁移，不扩大认证或历史例外；原始归档和证据适用范围保留。
- 不得自行改称 `server`、`gpu` 或改变已确认的分类、命名、层级及支持边界。确需调整时先说明原因、影响和迁移方案，与用户讨论并取得明确同意后再实施；约定内已授权的工作不重复索取确认。

目录表达代码组织，不能代替实际资源、产品归属和能力证据。没有实现的分类不要求建立空目录。

### 公共框架与厂商适配

- **公共层定义兼容性契约。** 命令派发、适配器基类、共享传输和数据模型构成框架。
  已有的参数和默认值、适配器入参与返回值、输出结构、错误和回退语义都属于契约。
  新增厂商或机型时，沿用这些接口与规范。
- **厂商差异放在适配器。** 通过现有扩展点处理厂商专用端点、字段映射、固件差异和能力判断。
  按平台、OEM、角色和代际注册适配器，并让实现遵循公共契约。
  例如，Lenovo GB300 从 `BootOptions` 补充 `nodebootorder` 名称和路径的逻辑
  放在 `oem/vendors/lenovo/nvl/gb300/compute_tray.py`，影响范围限于该适配器。
- **公共接口变更须说明理由并验证兼容性。** 先说明现有扩展点为何不足，列出受影响的
  调用方、适配器和外部行为。优先采用向后兼容的扩展。确需破坏兼容性时，明确迁移路径。
  除验证目标机型外，还要为受影响的现有实现补充或运行回归测试，按第 7 节做代表性实机验证，
  并记录缺少实机的组合。单一厂商的验证结果只覆盖该厂商的被测机型。

### inventory 语法与优先级

```
[compute]
vdc1-pro2-t10-gpu-cp-01 host=10.128.235.129
[compute:vars]
bmc_user=root
bmc_password=0penBmc
[all:vars]
timeout=5
[nodehealth:defaults]
jobs=18
timeout=10
node_timeout=30
```

- **注释**：整行 `# ...` / `; ...` 与行内 `# ...` 均忽略（`#` 之后即注释）。
- 地址键：`host=` / `bmc_ip=` / `ansible_host=` / `ip=`，或第 2 个裸 token。
- 变量优先级：`[all:vars]` < 组 `:vars` < 行内 `key=value`。
- 角色来自分组（`compute/nvswitch/powershelf`），缺失时按名字模式兜底。
- 角色凭据字段：compute `bmc_*`、nvswitch `nvswitch_bmc_*`、
  powershelf `powershelf_bmc_*`（缺失回退 `bmc_*`）。
- `[nodehealth:defaults]` 提供 jobs/timeout/node_timeout/summary 默认值，
  未显式传参时生效。
- `node_timeout` 是**每台机器的总墙钟预算**（秒，默认 30）：用尽后 Redfish/IPMI
  不再发起新请求，正在进行的请求也被夹到剩余时间，避免慢 BMC 拖死整批；
  仅能力命令生效，`scan` 不设（本身就是长任务），且**没有对应 CLI flag**。
- `hosts.list` 生成器按 `DeviceType` 归组：`PhysicalNode→compute`、
  `PowerShelf→powershelf`、`Switch` 名含 `-gpu-nvl-` → `nvswitch`，否则 `switch`。

计算节点的 Redfish 与 IPMI 凭据可独立配置：

```ini
[compute:vars]
bmc_username=redfish-user
bmc_password=CHANGE_ME_REDFISH
ipmi_bmc_username=ipmi-user
ipmi_bmc_password=CHANGE_ME_IPMI
```

`bmc_user` 是 `bmc_username` 的兼容名称；同一层同时配置时 `bmc_user` 优先。
IPMI 仅对未配置的字段回退到 BMC 值，显式空值保留。`--user` 和
`--password` 分别覆盖两种协议的对应字段。NVSwitch、Power Shelf 与 OS
凭据继续按角色独立处理。导入 `passwd.sh` 会保留独立的 IPMI 字段。
库存文件按 INI 内容解析；使用 `inventory.txt` 时传入 `-i inventory.txt`，
默认文件名仍为 `inventory.ini`。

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
角色由**命令前缀**决定（`node*`/`nvsw*`/`ps*`）；compute / nvswitch / powershelf
**各自有独立的 psu/temp/fan 传感器**，不能混在一起看，因此：

- 不带 noderange → 查该角色的整个分组；
- 带 noderange → 先解析，再按该角色过滤（跨角色的主机会被跳过并在 stderr 提示）；
- `nodelist`/`nodeping` 不限定角色，覆盖整个 inventory。

```sh
reachable=$(./nodeping --long vdc1-pro2-t10-gpu-cp-[01-18] \
            | awk -F: '/pingable/{print $1}' | paste -sd, -)
./nodetemp "$reachable" --errors-only
```

### 平台、OEM、角色与缓存

`runtime.build_device` 读取 BMC 服务根和首个 Manager/System 的身份信息。`model.platform_for` 区分 HGX（B200/B300）和 NVL（GB200/GB300），`model.odm_for` 独立识别厂商。角色来自 inventory 的显式 `role=` 或角色组。`oem.for_device` 用平台和 OEM 选择适配器。同一 NVL 平台的不同 OEM 可以走不同适配器。库存可用 `platform=` 和 `oem=` 显式覆盖。

同一厂商有多种平台时，可以在 `oem/__init__.py` 中用 `(platform, oem, role, generation)` 注册专用适配器。Dell NVL 计算节点由 `oem/vendors/dell/nvl/common.py` 提供 Redfish 虚拟介质状态查询，写操作需验证后再启用。 跨代共用的适配器把 `generation` 设为 `None`。设备身份与接口可参考 [NVIDIA RMS 硬件兼容表](https://docs.nvidia.com/rms/documentation/reference/hardware-compatibility-list/)。写操作需要按设备和固件版本验证后再注册。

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
KAYTUS 保留独立 OEM 标识。必要时用 `platform=`、`oem=`、`generation=`、`system_id=`
指定设备。新路径待实机验收，写能力按第 7 节单独验证。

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

[GB300 NVL 归档清单](redfish-archives/nvl/gb300/MANIFEST.json) 记录部分快照和定向补采数据。事件正文留在私有验收记录中。

### HGX B300 实机接口

Supermicro `SYS-822GS-NB3RT`（BMC `01.12.02.03`）使用主机机箱 `Chassis/1`，
其 GPU 底板还报告 HSC/HSCC。`nodepsu` 对主机电源按序列号合并新旧资源。
Aivres/KAYTUS `KR9288-X3-A0-F0-01`（BMC `2.03.ef`）使用 `Systems/1`
和 `Managers/1/VMMService`；`Systems/NV` 提供 GPU 序列号。
两款机器已实测 BIOS 暂存、PXE 设置和风扇切换。Supermicro 写入 `Bios/SD`。SYS-822GS-NB3RT 的 `base` 区分待生效值和当前值，
等待固件同步后单独执行电源循环，再读当前值。[Supermicro FAQ 40119](https://www.supermicro.com/en/support/faqs/faq.php?faq=40119)

KR9288 写入 `Bios/Settings` 时需要父 `Bios` 的 ETag。Supermicro 的介质
`stop URL` 按精确 URL 分离指定槽，固件可能保留 URL 配置。挂载需等待 Redfish 任务成功并核对 `Inserted`。实机上，KR9288 完成了 NFS 挂载、推出和原挂载恢复，Supermicro 通过 Apache 标准 HTTP 端口完成了 ISO 插入和推出。KR9288 的 `nodenetboot prefer` 把 `NetworkBbsPriority` 写入 `Bios/Settings`，使用父 `Bios` 的 ETag；`status` 可以读回待生效顺序。此操作调整网络启动组内的顺序，硬盘与网络启动组的相对位置保持原样。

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

Power Shelf 的 OEM 以 PMC 报告的身份为准，必要时用 inventory 的 `oem=liteon`、
`oem=delta`、`oem=megmeet` 或 `oem=flex` 覆盖。Lite-On 和 Delta 各用专用适配器。
Megmeet 和 Flex 分别在 `oem/protocols/megmeet.py` 和 `oem/protocols/flex.py` 接入通用发现。
未识别厂商使用通用适配器，具体字段和能力以设备实际响应为准。
旧设备未识别 OEM 或只报告 NVIDIA/DGX 时，保留现有 Delta PSU 传感器的只读回退。

新增 PMC 时，先验证标准 Redfish 资源，再按需要在 `oem/__init__.py` 注册
平台/代际适配器或 OEM/角色适配器。专用 PSU 读取在 OEM 回退表注册。
记录 PMC 型号、固件和实际接口，保留 `ps*` 命令契约。写操作需单独验证。
Delta 的固件清单回退有公开文档依据，Delta、Megmeet、Flex 仍待本站实机验证。

[NVIDIA Power Shelf 厂商与机型资料](https://docs.nvidia.com/multi-node-nvlink-systems/nvfupd-guide/examples/powershelf.html)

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
| 日志与任务 | `*eventlog`、`nodetask`、`*inventory --tasks` | 部分适配支持清日志。任务取消与诊断包待补 |
| 电源与控制台 | `*power` 状态，`nodeconsole` SOL | 按机型区分主电源、AUX 与 BMC 重启。NVSwitch/PowerShelf 单独验证 |
| 额外旧工具 | 健康监控、NVLink/UPHY、机箱与平台传感器盘点 | 阈值、遥测周期和告警规则需逐工具对照 |
| 管理控制面 | `nodebmc` 查询 BMC 身份、固件和时钟 | `reset`、`time --set` 按机型支持。账户和网络配置继续按机型补齐 |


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

1. **配置明确时直达。** 用 inventory 中的厂商、平台、代际和角色选适配器。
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
并在 inventory 模板中给出可用的 `platform`、`oem`、`generation` 配置。
对确实随设备变化的资源，仅发现本次命令需要的子集合。提交前记录请求数，
并测试直读失败时的回退及输出是否完整。

Lenovo GB300 的 `nodefan` 是已落地的只读示例。inventory 指定 `platform=nvl`、
`oem=lenovo`、`generation=gb300` 时，适配器通过 `inventory_fixed_caps` 声明
`fan` 可以跳过启动探测，一次 GET 读取 `/redfish/v1/Chassis/<chassis_id>/Thermal`。
默认机箱为 `Chassis_0`，同一次响应提供 8 路 PWM 和 16 路 RPM。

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
  HSC 2 GET / 2 路、温度 9 GET / 50 路、进风 1 GET / 1 路、监控 4 GET / 4 路。
  HSC 是托盘直流输入，不是机柜 AC PSU；写操作未因此获得认证。
- Lite-On `PF-1333-7RB` 和 `PF-1333-9RB`，PMC `CM-14MP-1RB` / `r1.3.9`：
  两种型号分别保留证据，复用同一布局。风扇 1 GET / 6 路、PSU 默认 1 GET / 6 路、
  PSU `--details` 8 GET / 6 路、温度 1 GET / 21 路。
  配置必须包含 `platform=nvl`、`oem=liteon`、`generation=gb300`；
  示例同时列出两种 Lite-On 和 Delta。仅身份已核对的现场设备补齐这些字段。

SMC 新增的可选扩展点为 `psu_read_sensors`：已有 `psu_sensor_chassis` 读取整组传感器，
不能表达“仅 GET 两个已知功耗传感器”。新扩展点保留原采集阶梯，只有声明它的适配器会使用，
现有适配器接口和 CLI 不变。SMC 固定路径只注册在 `nvl/smc/compute/gb300`；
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
- **统一的是策略和执行逻辑，不要求不同厂商或 CPU 写相同的 BIOS 字段和值。**
  OEM 仅维护目标配置、字段/枚举映射、资源路径和有依据的固件差异。
- CPU/目标身份识别、字段发现、完整性与类型检查、注册表可写性/允许值校验、
  预览、幂等判断、暂存、错误处理和全部目标回读应复用共享流程。
  新 OEM 不得复制一份完整流程；现有差异逐步收敛到明确、可测试的扩展点。
- 所有入口沿用 `nodebios NODE opt --dry-run` 和 `nodebios NODE opt`；
  预览不写入，缺字段/不支持值/身份歧义时整套拒绝，不做部分配置。
  缺少注册表等必要元数据时明确失败，不猜测枚举 ID。
- 保留 ETag、暂存地址、显示值/数字 ID 等真实固件差异；不得为统一代码而删除
  厂商必要校验。新增共享行为须回归已有 OEM 的请求、输出和失败语义。
- 统一目标为每 CPU 插槽一个 NUMA 域并关闭 CPU 虚拟化：
  Intel SNC/VMX 关闭；AMD NPS1、SVM 关闭，并检查额外 NUMA 拆分。
  SPEC 正式报告提供候选参考，不能覆盖用户策略或替代实机验收。
- `base`、`opt`、手动 `--set` 分开维护。共享化不暗中扩展 base 写入范围，
  不改变明确的手动设置；opt 不自动重启；暂存、激活、OS 拓扑与性能分别验收。

现状：SMC 与 Aivres/KAYTUS 的目标字典命名已统一，CPU 和路径检查已共享；
注册表、预览、暂存及回读仍有各自实现，属于后续收敛项，不能宣称流程已全部统一。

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
  提供 `nodebios NODE opt --dry-run`；检查完整字段、类型和允许值后再暂存，
  回读全部目标值。缺字段或不支持的值明确失败，不静默做部分配置。
  新增 `opt` 不自动重启；暂存、重启后的 active 回读、性能验证分别记录。
- **每个认证/复核机型必须留存脱敏实机样例、型号/固件清单、校验和与回放。**
  base 与 opt 的写入/生效分别验证，记录来源、时间、代码版本、原值/目标值、
  生效条件、回退方式及已知例外。纯软件测试不构成硬件写入或性能认证。
  沿用前述归档门槛；样例缺失、注册表或写入未验证时必须列为未完成验收。

SMC HGX `SYS-822GS-NBRT`（B200）和 `SYS-822GS-NB3RT`（B300）首批
`opt` 目标为：WorkloadProfile/SNC/IntelVirtualizationTechnology=Disabled，
PowerPerformanceTuning=OS Controls EPB，LatencyOptimizedMode=Enabled，
LLCDeadLineAlloc=Disabled，KTIPrefetch=Enabled，StaleAtoS=Disabled。
不改 C-state、SMT、内存频率和 MMIO；`base` 仍只有原先两项。
SMC HGX 的 Intel 配置现按能力选择，不再要求上述型号白名单。必须具备全部 8 项
字符串属性，且当前固件注册表允许目标值、字段可写；缺项时整套拒绝。
尊重显式 system_id，使用系统公布的 BIOS 和 @Redfish.Settings 暂存链接，
链接必须位于所选资源之下。只有上述两款已有型号在 Systems/1 下允许沿用
缺少链接时的 Bios/SD 兼容路径。固件若报告非 x86 架构则拒绝此配置；
新型号还须确认 CPU 厂商为 Intel：优先读取 ProcessorSummary，必要时沿所选系统的
Processors 链接读取全部 CPU。无法确认、列表不完整或混合厂商均拒绝写入。
已有两款型号在缺少 CPU 信息时沿用实机证据确认的 Intel 身份。
AMD 虽然也是 x86，仍明确报告尚无 AMD opt 配置，不能套用 Intel 参数。
AMD 手动 --set 不受此限制。SMC NVL 仍不支持此配置。
通用适配不等于新增机型认证；其他型号均待独立实机验证。手动 --set 保持独立。
HGX125（B200，BIOS 1.5）已验证
opt 暂存回读及电源循环后的 8 项 active 值；NUMA 从 4 恢复为 2，
8 张 B200 及 Slurm 注册通过验收，保留 DRAIN。
B300 实机 opt、GPU 性能收益尚未验证。证据见 `bios-profiles/smc/`。

参考：SMC SYS-112H-TN / X14SBH，单路 Xeon 6760P，BIOS 1.2，
SPEC CPU2017 报告 cpu2017-20250506-48072 与 cpu2017-20250506-48074：
https://www.spec.org/cpu2017/results/res2025q2/cpu2017-20250506-48072.html
该报告的 HPC/SNC=Enabled 不照搬；仅参考其缓存/预取候选。
低延迟模式另参考 Intel 826934（Xeon 6 Performance and Power Profiles）。
SMC opt 写入前须检查当前固件注册表，不能假定所有固件允许相同值。

### Aivres / KAYTUS BIOS opt

HGX 按 CPU 厂商和完整 BIOS 能力选配置，不要求型号白名单。Intel 候选关闭 SNC、VMX
和 Hardware Prefetcher；AMD 候选设置 NPS1、关闭 SVM 及 L3 Cache as NUMA。
已公布的 Node/Socket Interleaving 和 Virtual NUMA 控制也须关闭。
所有目标均须固件注册表确认可写及允许值；用父 BIOS ETag 暂存，逐项回读，不自动重启。
当前 KR9288 / BMC 2.03.ef 未公布 AttributeRegistry，因此拒绝自动 opt；手动 --set 保留。
SPEC 来源、采用与排除原因、归档证据及未验收范围见 [说明](bios-profiles/aivres/README.md)。

## 6. 如何扩展

### 新增一个对象（fan/psu/temp 之外的 subject）

1. 在 `config.CAPS` 加入对象名（`arguments.SUBJECTS` 由它派生）。
2. 新建 `caps/<subject>.py`，实现 `collect(device) -> list[reading]`，
   用 `ladder.first([...])` 串起多个回退步骤；复用 `caps/common.py` 的工具。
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

1. 在 `config.INFO_SUBJECTS` 加 `对象→支持角色`，并按需在 `config.INFO_ACTIONS`
   声明动作、`config.INFO_READ_WORDS` 补充"读取"词。
2. 新建 `subjects/<subject>.py`，实现 `collect(device, action, options) -> list[str]`，
   返回**完整输出行**（含 `<node>: ` 前缀）；复用 `subjects/common.py` 的工具。
   若对象有角色专有的固定路径（如 ps 的 NVIDIA 端点），在 `collect` 里先按
   `device.role` 分流，compute 转 `device.odm.<subject>`（power 的 nvsw 转
   `device.odm.nvswitch_power`）。
3. 在 `subjects/__init__.py` 的 `HANDLERS` 注册。
4. `arguments.INFO_COMMANDS` 会为每个支持角色自动生成 `<prefix><subject>` 命令；
   补 `pyproject.toml [project.scripts]` 与仓库根的符号链接。
5. 在 `oem/base.py` 的 `Oem` 加参考实现（GBXX 约定），各 vendor 按旧脚本覆盖；
   端点缺失时回退 `super()`。
6. 补 `tests/test_subjects.py`：`FakeRedfish` 增加 `post()`，样板见现有用例。

### 新增一个角色前缀

在 `config.ROLE_PREFIXES` 加 `前缀→角色`（如 `ib` → `ibswitch`），并在 inventory
里加对应分组；命令与 `_role_hosts` 的过滤会自动生效。

### 新增一个 ODM

1. 新建 `oem/{hgx,nvl}/<odm>.py`，继承 `oem/base.Oem`，设置 `name`、`fan_chassis`，
   按需实现 `fan_control`。
2. 在 `oem/__init__.py` 的 `_MODULES` 注册；如有别名加到 `_ALIASES`。
3. 若该 ODM 的身份字符串特殊，在 `model.SIGNATURES` 里加标记（注意顺序）。
4. 如果它的**读数据**也和通用路径不同，优先在 `caps/*.py` 的阶梯里加一个
   针对性的步骤（参考 Wistron 专用 `Sensors/Chassis_0_FAN_*` 就是走
   `_from_sensors` 命中的），而不是在 ODM 模块里重写整条收集逻辑。
5. 读取和写入都按[所有管理命令的端点选择](#所有管理命令的端点选择)接入。

### Lenovo GB300 compute tray 风扇控制

- `nodefan NODE auto` 用 `ipmitool raw 0x3a 0x05 0x00` 将风扇控制交回 BMC。
- `nodefan NODE max` 先用 `ipmitool raw 0x3a 0x05 0x01` 切换到手动，再用
  `ipmitool raw 0x3a 0x03 0xff 0x64` 设置 100% PWM。写入失败时尝试恢复自动控制。
- `--dry-run` 显示命令顺序。用 `nodefan NODE check` 回读各路 PWM 和 RPM。

`nodefan` 的路径选择见[所有管理命令的端点选择](#所有管理命令的端点选择)。

### 新增一个传输

新增 `transport/<name>.py`，暴露最小接口（如 `get/post`），在 `runtime._device`
里按需装配到 `Device`。错误统一抛 `errors.TransportError`。

## 7. 测试与验证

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

### 真机冒烟（改接口后必做）

```sh
# 从现有 hosts.list 生成 inventory
./nodetools inventory import /path/to/hosts.list /path/to/passwd.sh /tmp/nt.ini
./nodetools inventory show -i /tmp/nt.ini | head

# 单台下钻，确认字段（前缀定角色）
./nodefan  vdc1-pro2-t10-gpu-cp-01 -i /tmp/nt.ini
./nodetemp vdc1-pro2-t10-gpu-cp-01 -i /tmp/nt.ini --summary
./pspsu    vdc1-pro2-t10-gpu-pwr-01 -i /tmp/nt.ini

# 批量与只报错
./nodetemp vdc1-pro2-t10-gpu-cp-[01-03] -i /tmp/nt.ini --errors-only
```

**注意**：`--action`（fan `auto/max`）会真正改动设备状态，
测试时先在单台、且确认可回退的机器上做，不要整批跑。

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

#### 计算托盘 MAC 验收

每种计算托盘的机型、代际及 BMC 固件组合都必须验证 `nodemacs`。核对端口标识和 MAC，
排除 BMC 管理口及全零和广播占位地址。记录网卡配置及实测数量，区分缺失、读取失败和暂未验证。
验收只需访问 BMC，可在安装操作系统前进行。

```bash
./nodemacs 'HGX[390,654]'
```

| B300 机型 | 已验收 BMC 固件 | 计算托盘 MAC 行数 / GET | `nodemon` GET |
| --- | --- | ---: | ---: |
| Supermicro SYS-822GS-NB3RT | 01.07.04.00、01.12.02.03、01.12.05.00 | 6 / 1 | 9 |
| Aivres/KAYTUS KR9288-X3-A0-F0-01 | 2.03.ee、2.03.ef | 12 / 30 | 3 |

Supermicro 使用系统 EthernetInterfaces，Aivres/KAYTUS 使用机箱 NetworkAdapters 的端口及设备功能。
每个固件组合的 GET 顺序、读数和脱敏 fixture 见 `certified-reads.json`。这两款 B300 可以用
inventory 中经 BMC 核对的 `system_model` 启用机型直读，参见 `inventory.hgx.example.ini`。
其余机型的计算托盘 Redfish MAC 仍待验收。

BCM 实际库存覆盖 254 台已识别节点。批量风扇与 PSU 各有 253 台通过完整性检查。
HGX169 的 6 个风扇读数都标为 Absent，HGX613 的 BMC 只报告 5 个 PSU；单独复测结果一致。
这两台分别列为风扇及 PSU 验收未完成。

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
`docs/redfish-archives/<platform>/<generation>/`。`MANIFEST.json` 使用 schema 2，
只索引厂商、角色、型号、固件及子清单路径。详细记录按型号拆到
`manifests/<oem>/<role>/<model>.json`，同型号的固件、采集范围、缺口和回放放在一起。
子清单的 `samples[].file` 相对平台/代际目录。同目录的 `SHA256SUMS` 覆盖总索引、
全部子清单和压缩归档。新增证据时同步更新这三部分，见
[归档目录说明](redfish-archives/README.md)。
推送前复查归档内的现场标识和凭据，验证校验和并运行对应的离线回放。
现有示例见 [HGX B300 归档清单](redfish-archives/hgx/b300/MANIFEST.json)。

验收流程先以 `redfish dump --path` 优先收集正常路径，再检查关键 URI（含查询和分页）的
HTTP 状态和响应。宽扫不全时补采，明确哪些资源未采、返回非 2xx、超时或被排除。
`redfish dump` 不采 Account/Session 类资源、TaskService 或事件 Entries；按需另留受限证据。
保留零值、空集合、缺字段、告警和分页链。压缩为 gzip 并写 SHA-256，确认可解压并试跑离线回放。
用可审查的小型脱敏 fixture 断言正常、缺页和回退的生产请求顺序，参见 `certified-reads.json`。
常规 `redfish replay` 可检查解析结果。传感器验收须加 `--expect-rows` 并按顺序重复
`--expect-path`。严格模式沿生产 Runner 选路，只替换离线传输；读数数量、GET 顺序或成功响应
不符合就退出非零。可直接读取 `.json.gz`。预期值来自同机型、同代际、同固件的实机记录。
`nodemon` 回放一次温度与功率采样。归档未配置 `system_model` 时，可用 `--system-model` 指定同固件验收记录中的主机型号，按该机型走直读。

HGX B300 三份主归档的风扇、PSU、温度、进风口和监控均纳入自动回放。
型号子清单的 `replay_gaps` 列出 MAC 回放缺少的响应，`missing_archives` 列出待补采的固件组合；总索引用 `missing_firmware` 汇总。KAYTUS `2.03.ee` 和 Supermicro `01.12.05.00` 仍需实机采集。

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


## 8. 代码风格与提交约定

### 命令必须保持精简

- 日常流程使用少量位置参数和有用的默认值。标准形式为 `命令 节点 [动作]`；默认动作是只读查询，不要求重复输入 `status`。
- 文件转换直接接收输入和可选输出。库存统一使用 `nodetools inventory import HOSTS_LIST PASSWD_FILE [INVENTORY]`，默认创建或合并 `inventory.ini`；禁止重新引入导入专用的 `-i`、`--apply`、`--from` 等重复参数，不要求先 touch 文件。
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


帮助布局统一为“简介 → 参数 → 示例”，以 `nodebios` 为准。
示例放在帮助末尾的 `epilog`，不得混入 `description`；保留原有用法和操作说明。
普通、完整及中文帮助保持同一顺序；高级示例合入同一个示例区，不重复标题。
`tests/test_help_examples.py` 自动遍历公开命令和子命令检查布局、示例可见性与参数解析。


### 命令顺序与调试（硬性要求）

设备命令统一为 `程序 节点 [资源] [动作] [参数]`，默认动作必须只读。
示例：`nodefw NODE`、`nodefw -x NODE show`、`nodeos NODE bmc listuser`。
帮助和新示例使用节点在前；调整顺序时保留旧写法兼容。
所有公开命令及独立解析的子命令都必须支持 `-x/--debug` 并传给实际执行。
嵌套解析器不得覆盖外层调试状态。Redfish 调试须含可复现 curl、准确 URI 和 HTTP 状态。
自动测试验证命令树参数、帮助示例和真实执行的 stderr，独立入口不豁免。

调试覆盖必须遍历完整公开解析器目录，包括独立审计模块、交换机包装命令及 `gen_*` 脚本；
不得退化为只枚举几个主入口。新增入口必须被目录自动发现并接受同样检查。
测试实际执行的调试输出，不能仅断言参数存在。调试写入 stderr，不污染 JSON/JSONL/CSV。
审计工具必须复用 `cli._apply_defaults`，继承 inventory 的请求及节点超时，并允许显式覆盖；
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
- `Switch` 组里非 `-gpu-nvl-` 的交换机暂归 `switch` 组，尚无对应能力（无 `nvsw*`
  命令命中）。
- 控制动作（`--action`）只覆盖已确证的几条 IPMI raw / Redfish PATCH / racadm；
  新增前请回读对应 OEM 脚本确认字节。
- 角色命令会把跨角色的选择结果过滤掉并在 stderr 提示；`nodelist`/`nodeping` 不限定
  角色，覆盖全部。`nodeping` 与旧脚本一致，用单包 flood 探测
  （`ping -M do -f -c 1 -W <t> -w <t>`），需要与旧脚本相同的权限（root），因此会
  像旧脚本一样产生瞬时突发流量。无 BMC 地址的主机按 `No BMC IP found` 归类
  （`--long` 时逐台显示）。
- 尚未做：`nodesensors`（MetricReports 遥测）、结果落库/告警、其余命令的结构化输出、`nodecable`/`nodeflapping`（SSH）、`nodemon.ipmi`。
- 信息对象的 `clear`（清日志）与 `reseat` 等动作因旧脚本本身依赖外部工具
  （`onecli`、`racadm`）或返回体为空，输出细节未逐一比对；改动前回读旧脚本。

- `ibswhc`、`spxswhc`、`ibswmon` 和 `spxswmon` 已迁入，待有可访问的 IB/SPX 交换机时验证日志读取权限和温度告警。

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

新增四份脱敏主归档：SMC GB NVL `70.02.02.01`、Lite-On PF-1333-7RB /
PF-1333-9RB `r1.3.9`、NVIDIA N5500_LD `88.0002.1962`。清单与 SHA-256
位于 `redfish-archives/nvl/gb300/`。宽扫是部分覆盖，清单保留停止原因、未采数量和传输错误；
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

### generic 平台

传统服务器放在 `oem/generic/`，按实报型号及已注册代际选择。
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

本次继承审计覆盖全部 OEM 类及注册表：DL325/DL380 改为并列 HpeIlo；Kaytus/Aivres、SMC 通用/B300、Wistron 通用/GB300 改为公共协议基类下的并列入口；HPE NVL GB200/GB300 拆为各自入口。DGX B200/B300 暂保留公共 Blackwell 入口：现有 fan/PSU 固定读仅在历史未复核记录中，缺少独立认证证据，不能通过拆类扩展历史例外；逐型号分离仍需补证据。DeltaPowerShelf、SmcNvl 等厂商/角色回退可作协议父类，其存在不代表未知型号已验证。

HPE DL380/iLO 6 v1.80 实测：开关 PATCH 返回 InterfaceDisabledResetRequired/ResetRequired，标志值不是已生效证明；SomePendingReset 即使开关为 true 也阻断。挂载命令不自动重置 iLO。测试单独 GracefulRestart 管理器后确认 Current，再完成 HTTP/HTTPS mount→主机 NODETOOLS_TEST→eject；每次已开启挂载为 10 GET + 1 POST。原开关已恢复 true、两槽为空，主机 Boot/PowerState 一致。证据见 tests/fixtures/hpe_dl380_vm_readiness.json 及模型 manifest 的 virtual_media_readiness_validation。

[HPE 官方字段定义](https://servermanagementportal.ext.hpe.com/docs/redfishservices/ilos/ilo6/ilo6_179/ilo6_manager_resourcedefns179)：`VirtualMedia.ProtocolEnabled`, `Oem.Hpe.ConfigurationSettings`.


### GB300 已验证产品与三角色基线

已验证的 GB300 产品厂商为 SMC、Wistron、Lenovo；其他整机厂商尚未由用户验证。
三家的 compute_tray、nvswitch_tray、powershelf 均必须保留在各自
`vendors/<vendor>/nvl/gb300/` 下，不把组件供应商另列成整机产品。
Delta、LiteOn、Flex、Megmeet 是组件供应商；共用协议可放协议层，
实际产品入口、角色归属和历史验证记录必须留在对应 GB 型号中。

[固定迁移基线](NVL-VALIDATED-BASELINE.json)记录三家既有角色验证事实。
Wistron 已从原开发记录、库存示例和历史提交找回 Delta NVIDIA_PMC 3.1.6、
NVIDIA N5500_LD 88.0002.1961 的配套关系。SMC、Lenovo 的未恢复明细继续追溯；
“历史资料待找回”不等于“未验证”，不得删除既有结论，也不猜测具体绑定。
该基线不是逐能力整机认证报告，不扩展现有型号/固件/动作/后端证据。

运行时 `product_vendor` 表示整机产品归属，`oem` 仍表示实际被管理组件的厂商。
例如 Wistron GB300 电源架配置 `product_vendor=wistron`、`oem=delta`；
NVSwitch 使用 `product_vendor=wistron`、`oem=nvidia`。
产品入口按实际组件身份复用现有实现，不从计算托盘厂商猜测组件。
选择器注册只代表代码可选，不代表每个供应商变体都在该整机中实测过。

三家原实机环境已不可用，整改复用既有样本、NVOS 记录和控制记录离线回归，
核对原路径、完整读数、动作及恢复语义；不得将重做实机验证作为迁移前提。
新增功能或原记录未覆盖的能力保留独立状态，不能据此否定已有验证。
迁移必须对照“原验证记录→产品角色入口→实际组件实现→回归结果”，不能只数类和测试。
