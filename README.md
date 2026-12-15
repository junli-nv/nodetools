# nodetools

[文档索引](docs/README.md) · [开发指南](docs/DEVELOPMENT.md)

[English](README.en.md) | 中文

统一管理不同厂商普通服务器、HGX 计算节点和 NVL 系统的 Python 工具，使用 Redfish、IPMI 和 SSH 接口。它把按 OEM
分叉的 `node*`/`nvsw*`/`ps*` shell 脚本收敛成一套 `node*` 风格命令族：**前缀定角色**
（compute tray / NVSwitch / power shelf），**后缀定对象**。

当前已实现三组对象：

- 传感器：**fan / psu / temp**（按角色适用，NVSwitch 不注册 fan），另加 **inlet**（入风口温度检查，仅 compute）；
- 信息：**power / eventlog / inventory**（三种角色各一套）；
- 启动：**boot / bootorder / netboot / macs / bios**（仅 compute，见下文）。

命令本身的输出固定为英文（字段、状态、日志行都不翻译）；只有文档提供中英双语。

## 快速开始

先把唯一的 [inventory.example.ini](inventory.example.ini) 复制为 `inventory.ini`，
保留需要的厂商/机型，修改示例地址和 `CHANGE_ME` 凭据。SMC/Lenovo 配套组件的 OEM
占位符须按实际库存补齐，不能由计算节点厂商猜测。

```bash
cp inventory.example.ini inventory.ini
./nodelist --by-group
./nodefan dl380 check
./nodepower dl380 status --backend redfish
./nodepsu smc-gb300-01 --details
./nvswtemp wistron-gb300-sw01
./pspsu wistron-gb300-ps01 --details
```

命令角色不变：`node*` 管计算节点，`nvsw*` 管 NVL 的 NVSwitch，`ps*` 管 NVL 的 powershelf。
已验证的 GB300 整机厂商是 SMC、Wistron、Lenovo；其他厂商 GB300 尚未验证。
[历史基线](docs/NVL-VALIDATED-BASELINE.json)分别保留已有验证事实、逐能力证据和待找回资料。
[机型资料说明](docs/hardware/README.md)及[总索引](docs/hardware/MANIFEST.json)
按厂商/机型将 BIOS 配置资料和 Redfish 归档放在一起。


`scan` **不是必须的**：`nodelist`/`nodeping` 以及所有 `node*`/`nvsw*`/`ps*` 命令
都能直接运行。`scan` 只是**给 `fan`/`psu`/`temp` 提速**（按机型缓存 Redfish 映射，
取一台做模版即可），缺省时这些命令回退到实时发现；`power`/`eventlog`/`inventory`
根本不读该映射。

推荐顺序（第 0 步一次性，第 2 步可选）：

```sh
# 0) 生成 inventory（一次性）。hosts.list 每行是 `DeviceType Hostname BMC_IP`
./nodetools inventory import hosts.list passwd.sh

# 1) 先看有什么、哪些 BMC 可达（无需先 scan）
./nodelist                      # 按角色聚合的节点列表
./nodeping --long               # 逐节点 BMC 可达性

# 2) 可选：扫描一次并缓存每种机型的 Redfish 映射（fan/psu/temp 提速）
#    GB300 各选一台 compute tray、NVSwitch、power shelf
./nodetools scan cp01 nvl01 pwr01 --timeout 5

# 3) 开始用
./nodetemp  cp[01-18] --summary # 每个节点一行汇总
./nodepower cp01                # 电源状态（读取）
./nodeeventlog cp01             # HMC 事件日志
./nodetools nodefan cp01 check  # 读取风扇健康状态
```

用 `inventory import hosts.list passwd.sh` 创建或合并 `inventory.ini`，一次导入节点和凭据。
无需预先创建目标文件。地址冲突和已有节点设置保留；凭据按协议独立导入，文件权限为 0600。

```sh
./nodetools inventory import hosts.list passwd.sh
```

### 清单来源与凭据

正常使用无需 BCM。可以直接编辑平台示例生成 `inventory.ini`，也可以手写
`hosts.list`（文件名可自选，通过 `--from` 指定）：

```text
PhysicalNode cp01 192.0.2.11
NVSwitch nvlsw-01 192.0.2.41
PowerShelf shelf-01 192.0.2.51
IBSwitch ib-leaf01 192.0.2.61
EthernetSwitch eth-leaf01 192.0.2.62
```

需要独立凭据文件时，用通用模板或手工编写 `passwd.sh`：

```bash
./gen_passwd.sh -o passwd.sh
# 编辑 passwd.sh，填写实际凭据。
./nodetools inventory import hosts.list passwd.sh inventory.generated.ini
```

`gen_passwd.sh` 生成可编辑模板，不查询 BCM，不覆盖已有凭据文件。
模板保留原有 `cmsh` 查询路径，供使用 BCM 的环境查阅；也可从自己的记录填写。
`--passwd-file` 读取普通赋值和简单变量引用，不 source 或执行文件。
旧字段 `bmc_username`、`nvswitch_bmc_pass`、`nvswitch_os_pass`、
`powershelf_bmc_pass` 会转换为当前库存字段。IB/SPX 旧变量保留为兼容信息；
当前交换机 SSH 工具使用 OpenSSH 配置/密钥或 `SSHPASS`。
凭据模板及含导入凭据的输出权限为 0600。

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


使用 BCM 时，可选运行独立导出适配器：

```bash
# 在配置好 cmsh 的 BCM 管理节点执行；其余工作流不需要 cmsh。
./gen_hosts.sh -o hosts.bcm.list
./nodetools inventory import hosts.bcm.list passwd.sh inventory.generated.ini
```

`gen_hosts.sh` 只读查询 BCM，导出 PhysicalNode、NVSwitch 和 PowerShelf，
校验地址后原子写入清单；查询失败、数据缺失或空结果不会覆盖旧文件。
IB/Ethernet 条目可在清单中补充。生成后的 inventory 可独立使用，
后续维护不需要连接 BCM。已有库存继续使用 `inventory import` 合并节点和凭据。

### 分组和帮助

统一使用 [inventory.example.ini](inventory.example.ini)。其中按厂商和代表机型分组，包含 NVL 三角色、独立凭据及查询示例。复制为 inventory.ini，只保留需要的机型并替换占位符。
使用主机列表和凭据文件直接导入。旧 SMC/AVR 标签会保留为可用 --group 选中的组。
纯分组可用 HGX[531-602] 这样的范围引用库存中已定义的节点。

```bash
./nodetools inventory import /path/to/hosts.list /path/to/passwd.sh
./nodelist --by-group
./nodelist --by-group --group SMC-L1POD2
./nodepsu --group AVR-L5POD4
./nodebios --help
./nodebios --help-zh
./nodebios --help-full-zh
```

### 主机可用性与结构化读数

```sh
./nodealive HGX390
./nodealive 'HGX[390-394]' --slurm --errors-only
./nodealive 'HGX[390-394]' --slurm --json
./nodepower HGX390 status --json
./nodepsu 'HGX[390-394]' --json
```

`nodealive` 分别显示 BMC ping、电源、主机 ping 和 SSH 服务握手。默认用节点名
连接主机，也可在 inventory 中设置 `ssh_host`。`--slurm` 另外读取调度状态。
有节点降级时退出码为 1。SSH 检查只读取服务握手信息。

`nodealive`、`nodeping`、`nodepower` 的状态查询和传感器查询支持 `--json`
或 `--format json`，每台节点一条 JSON 记录。`schema_version=1` 的记录包含
`node`、`command`、`role` 和 `status`。传感器记录包含 `readings` 和 `error`，
逐路健康状态见 `health`。缺失读数为 `null`。`nodemon --json` 等同于原有的 `--format json`。

传感器文本、详情和 CSV 中，功耗、温度、风扇转速和百分比四舍五入到整数，电压和电流保留一位小数。缺失读数显示 NA。JSON 和健康判断保留采集精度。

### IB 和 SPX 交换机健康检查

在 `inventory.ini` 的 `[switch]` 中添加交换机。`host` 是 SSH 管理地址，
`ssh_host` 可覆盖它，`ssh_user` 可设置登录用户名。登录方式沿用 OpenSSH 配置。

```sh
./ibswhc 'ib-leaf[01-04]'
./spxswhc 'spx-leaf[01-04]'
./spxswhc spx-leaf01 --dry-run
./spxswhc spx-leaf01 --checks ./my-checks.sh
./ibswmon 'ib-leaf[01-04]'
./spxswmon spx-leaf01 --count 3 --interval 5
```

每台输出一行。`EnvNG` 是异常环境项，`TmpNG` 汇总 syslog 中匹配的告警，
`NA` 表示这次未能读取。改温度规则时编辑 `ibswhc` 的 `patterns` 或
`spxswhc` 的 `alarm_pattern`。也可用 `--checks` 指定自己的 Bash 文件。

`ibswmon` 和 `spxswmon` 默认采一次 CSV，按各自机型显示两路温度、风扇方向、风扇和 PSU 状态。
每台采集完成后立即输出。缺值为 `NA`。SSH 错误写到 stderr，CSV 仍保留该节点。
要改采样项，编辑各自脚本的 `CHECKS` 段。自定义 `--checks` 按表头顺序输出五行，缺值填 `NA`。

## 安装 / 运行

无需安装，直接用仓库里的启动器：

```sh
./nodefan cp[01-18]
```

也可以安装 console scripts（每个命令一个）：

```sh
pip install .
nodetemp --group compute --summary
```

## 命令

命令名 = 前缀 + 对象，与旧脚本一致：`node` = compute tray，`nvsw` = NVSwitch，
`ps` = power shelf。GBXX 三个前缀都要；BXX 只用 `node*`。

计算节点 `nodefan` 默认每节点一行列出转速。接入时按机型固定 `nodefan` 显示单位。默认 RPM，确认仅提供 PWM 或百分比的机型声明 `fan_display_unit = "%"`。RPM 缺失时显示 NA 或明确报错，即使仍有 PWM 也不切换单位。禁止把 PWM 或百分比换算成 RPM。`nodefan NODE --details` 按编号、名称、数值、单位、健康状态列出全部通道（含 PWM）。保留零转速和缺失值的区别。健康检查、汇总和 JSON 保留全部通道。`check` 逐风扇显示健康状态，配合 `--errors-only` 可只看异常。`auto` 和 `max` 由 OEM 适配器处理，Netweb 的 `low` 和 `opt` 分别固定为 50% 和 80% PWM。用各工具的 `--help` 查看动作含义，通用参数见下文。

`nodemon` 所有计算节点的 CSV 统一输出 TIMESTAMP,NODE,MODEL,INLET_C,POWER_W,GPU_W,FAN_MIN,FAN_MAX，单位为 °C、W、RPM。SMC B300 已读取总 GPU 功耗；B200 暂为 NA。所有厂商的 CSV 读数均四舍五入到整数。所有监控读数无有效值时均显示 NA，不单独打印缺值提示。混合批次使用同一表头。逐路供电请用 nodepsu。支持 --count、--interval 和 --json。

Lenovo GB300 的 `PSU_79_W` 和 `PSU_84_W` 是 BMC 的 HSC0 和 HSC1 功耗读数。整机瞬时功耗缺测时，`POWER_NODE_W` 使用 BMC 报告的机箱平均功耗，JSON 会标记 `aggregation: average`。

```bash
./nodemon 'HGX[390,474]'
./nodemon 'HGX[390,474]' --interval 10 --count 6 --format json
```

只上报电流的单相 PSU 可以用现场电压和功率因数估算。示例中的 230 V 和 0.95 要换成现场参数。

```bash
./nodemon HGX390 --psu-voltage 230 --psu-power-factor 0.95
```

也可在 inventory 的主机或组变量中设置 PSU 输入电压 `psu_input_volts` 和功率因数 `psu_input_power_factor`。命令行参数覆盖 inventory。实测输入电压和功率因数优先。


PSU 默认输出 `ID,Health,Reading`。用 `nodepsu --details HGX390` 查看名称、厂商、型号、固件、健康状态、输入功率（W）和输出功率（W）。未提供的字段显示 `NA`。
只读传感器查询按 Ctrl-C 立即退出，返回退出码 130。

```
# 传感器
nodefan  <noderange> [status|check|auto|max|low|opt]
nodepsu  <noderange> [status|check]
nodetemp <noderange>
nodemon  <noderange> [--count N] [--interval SEC] [--format csv|json]
nodeinlet <noderange> [check] [--target C] [--tolerance D]
nvswpsu  <noderange> [status|check]
nvswtemp <noderange>
psfan    <noderange> [status|check|auto|max]
pspsu    <noderange> [status|check]
pstemp   <noderange>

# 信息
nodepower    <noderange> [status|on|off|cycle|reset|reseat]
nodeeventlog <noderange> [status|bmc|hmc|clear]
nodeinventory <noderange>
nvswpower    <noderange> [status|on|off|cycle]
nvsweventlog <noderange> [status|bmc|clear]
nvswinventory <noderange>
pspower      <noderange> [status|on|off|cycle|reset|reseat]
pseventlog   <noderange> [status|clear]
psinventory  <noderange>

# 启动（仅 compute）
nodeboot      <noderange> [pxe|disk|bios|cdrom]
nodebootorder <noderange>
nodenetboot   <noderange> [list|status|prefer|pxe]
nodemacs      <noderange>
nodebios      <noderange> [status|base|pending]
nodevm        <noderange> [status|enable|mount|umount|insert|eject|stop|media|lic] [image]

# 控制台（仅 compute）
nodeconsole   <noderange> [open|close]        # SOL 串口控制台

# 通用
nodelist [selector] [--long | --by-group]
nodeping [selector] [--long] [--ping-timeout S]
nodetools scan <host> [<host> ...] [--timeout S] [--clear]
nodetools inventory import HOSTS_LIST PASSWD_FILE [INVENTORY]
nodetools inventory show [INVENTORY]
```

NVSwitch 的 `nvswpsu` 和 `nvswtemp` 通过 SSH 从 NVOS 读取。在 inventory 配置 `nvswitch_os_user`，可用 `nvswitch_os_host` 覆盖主机名。密码登录优先读取 `nvswitch_os_password`，未设置时读取旧字段 `nvswitch_os_pass`，并需要 `sshpass`。如果交换机托盘只提供 HSC DC 输入，`nvswpsu --details` 输出 `HSC-DC-IN,电压(V),电流(A),功率(W)`。机柜电源架的 PSU 用 `pspsu` 查询。 `-x` 显示 NVOS 的 SSH 主机名、连接 IP、用户名、明文密码及其配置来源。

任何命令也可写成 `nodetools <command> ...`；旧短名 `list`/`ping` 是
`nodelist`/`nodeping` 的别名。

**不带任何参数运行某个命令（如 `./nodepower`）会打印该命令的用法并以非 0 退出**，
而不是回退查询整个角色分组。要查询整个角色请显式加 `--all`（或 `--group G`）。

* `noderange` 是 hostlist 表达式（`cp[01-18]`）、inventory 组名或主机名。它会被
  收窄到前缀所对应的角色。也可改用 `--group G` / `--all`（`--all` 也会收窄到该
  命令的角色）。
* 传感器默认读取状态。风扇的调速动作由 OEM 决定；PSU 查询为只读。设备电源动作通过 `power` 命令执行。
* 传感器输出为逗号分隔字段；信息命令原样逐行输出 `<node>: <line>`（见下文）。
* `nodetemp` 逐传感器显示 `ID,名称,状态,读数`。
* `nodeinlet` 默认每台一行，例如 `HGX390: 22`。用 `check` 查看阈值判定。
* `nodeinlet`（仅 compute）取机箱进风温度（GB200 为 `Chassis_0_Front_IO_Temp_0`，
  其他 ODM 为 `Inlet_Temp`/`Ambient_Temp` 等），排除处理器模块/PDB 等内部进风点；
  读数按目标值判定 `OK`/`HIGH`/`LOW`（默认目标 25℃、容差 ±5，即 20–30℃ 为 OK，
  可用 `--target` / `--tolerance` 调整）。进风传感器只在一个 chassis 上，`nodeinlet`
  直接按优先顺序探测 chassis 并在首个命中处停止（不再遍历全部 chassis，也不读 scan
  模板），单个节点约一次 Redfish 请求。NVSwitch tray 与 power shelf 的 BMC 不暴露机箱进风传感器，
  故不生成 `nvswinlet`/`psinlet`。

### 信息命令（power / eventlog / inventory）

这组命令**每一条对应一个旧脚本**，输出格式与旧脚本逐字对齐：

* **power** — `nodepower` 默认使用 IPMI。加 `--backend redfish` 使用 Redfish。`reseat` 使用厂商专用实现。为节点指定 `system_id` 或多个节点共用 BMC 时，普通电源写操作需用 Redfish。

  IPMI 状态查询遇到瞬时通信故障时最多尝试 3 次，遵守原单次超时和剩余节点预算。认证或权限错误、电源写操作不重试。显式 IPMI 不自动切换协议。可用 `./nodepower 'HGX[390-443]' status --backend redfish` 对比；旧 `nodepower.avr` 状态查询也使用 Redfish。
  `nvswpower`/`pspower` 是 NVIDIA 专有基础设施，默认固定走 Redfish 复位
  （`Systems/System_0` 的 `ComputerSystem.Reset`）；Compal 的 NVSwitch 走
  `Systems/Self` 且 `reseat` 为 `FullPowerCycle`。
  通用 NVSwitch 适配器将 `cycle` 映射为 `PowerCycle`。使用资源选择器的 NVSwitch
  通过发现型适配器读取 `status`，包括 GB300 站点中指定 `System_0` 的配置。
  `nodepower status` 将 Redfish 和 IPMI 的状态统一为 `On`、`Off` 等值，状态缺失时显示 `N/A`。 Redfish 只读时，若多个 Systems 条目中只有一个主机报告有效电源状态，可自动选中该主机。
* **eventlog** — `nodeeventlog` 默认读 `[HMC]`（`HGX_Baseboard_0` EventLog），
  `bmc` 读 `[BMC]`（IPMI SEL），`clear` 清 BMC/HMC 日志；各 OEM 覆盖各自的 Sol/
  PlatformLog/BIOS 集合。
* **inventory** — 读 `UpdateService/FirmwareInventory`（compute 行 `name:Id Version`，
  nvsw/ps 行 `name: Id Version`；AMI/BYD/GIGABYTE/DGX/Lenovo 各自覆盖）。

### 启动命令（boot / bootorder / netboot / macs / bios / vm）

这组只对 **compute tray** 有意义（`nvsw*`/`ps*` 无此对象）。默认 NVIDIA GBXX 实现
与旧脚本逐字对齐，各 ODM 覆盖各自的端点（端点缺失时回退基类）：

* **boot** — `nodeboot` 默认用 IPMI 设置下次启动设备（默认 PXE），加 `--backend redfish` 则使用 Redfish `Once`。为节点指定 `system_id` 或多个节点共用 BMC 时，写操作需用 Redfish。两种后端各自报告失败。Supermicro B300 的 `bios` 会写入并核实单次 UEFI 启动覆盖。
* **bootorder** — `nodebootorder`：读 `BootOptions` 与 `Systems/<id>` 的
  `Boot/BootOrder`，逐项打印 `Id`/`DisplayName`/`UefiDevicePath`。
* **netboot** — `nodenetboot`：默认和 `status` 只读列出 PXE 项。`prefer` 按网卡特征设置持久优先级。KAYTUS KR9288 的 `status` 同时显示当前和待生效的 PXE 顺序。
* **macs** — `nodemacs HGX390` 通过 BMC 查询计算托盘的 MAC，适合部署操作系统前使用。
* **bios** — `nodebios [status|base|pending]`：`status` 读当前 BIOS 设置（过滤掉
  厂商噪声键）；`pending` 读待应用设置，`base` 写入受支持的 BIOS 预设。
* **vm** — `nodevm [status|enable|mount|umount|insert|eject|stop|media|lic] [image]`：
  虚拟媒体（挂载/弹出 ISO）。仅显式支持的机型允许写入。NVIDIA NVL/AMI（动态发现 `BMC_ID`/VMI，走
  `AMIVirtualMedia.EnableRMedia` + `VirtualMedia.InsertMedia`）；Compal/Netweb/
  Aivres/SMC/Dell 各自实现（Dell 走 `racadm remoteimage`）。`image` 支持 `smb://`
  （Compal/Netweb/GBXX）、`http://`（SMC/Dell）、`nfs://`（Aivres），`--vm-user`/
  `--vm-password` 覆盖 SMB 凭据。
  `mount URL` 是统一挂载入口，`insert URL` 与它等价。AMI、Compal、Netweb 和 Dell
  先启用远程媒体再插入。Aivres 传 NFS ISO URL，先挂载其目录再插入该 ISO；
  `eject` 也须指定该 URL。SMC 直接插入。`status` 查询当前状态。
  Compal 正常弹出失败后可显式执行 `stop URL`，调用专用停止接口。Netweb 的
  `stop URL` 使用标准弹出接口，按 BMC 报告的完整 URL 匹配目标。

Wistron GB300 的 `nodebios pending` 读取 BIOS 公布的 `SettingsObject`。`nodenetboot status` 默认查询主系统 `system`，可用库存 `system_id` 覆盖。`nodevm status` 从主系统查询虚拟介质槽位，已实机验证 CIFS 挂载和弹出。用 `nodevm HOST mount smb://SMB_HOST/share/probe.iso` 挂载，用 `nodevm HOST eject URL` 按完整 CIFS URL 弹出。

> 注意：`nodebios base` 写入 BIOS 预设。支持的机型至少关闭 SNC 和 CPU 虚拟化。标准 Redfish 路径要求能识别两项并读回待应用值，缺少明确字段时报错。Supermicro SYS-822GS-NB3RT 会读回待应用值。写入后等待 4 分钟，再执行 `nodepower HOST cycle`。重启后用 `nodebios HOST status` 检查生效值，待操作系统启动后可再核对实际 NUMA 拓扑。`pending` 只读取。部分机型的 `nodenetboot` 会**修改** BMC/BIOS；
> `nodevm` 的 `enable`/`mount`/`insert`/`eject`/`umount`/`stop` 也是写操作。

加 `-x` 时，IPMI 请求在标准错误输出实际执行的完整命令。

### 控制台（nodeconsole）

计算节点必验 CAP-CONSOLE。至少用一种获准的后端看到真实主机串口提示或输出，按 Ctrl-] 退出并确认会话已释放。仅登录 BMC 不算通过。在空闲端口使用 `nodeconsole HOST open --console --no-log --no-reconnect`，该模式不预先断开会话。旧版 IPMI open 可能断开他人连接。IPMI 和 SSH 日志不直接记录键盘输入，远端回显仍可能包含敏感信息。

`nodeconsole HGX390` 默认走 IPMI SOL。BMC 提供 SSH 串口时，用 `nodeconsole HGX390 --ssh`。SSH 默认连 BMC 地址的 22 端口。可在 inventory 里设置 `sol_ssh_host`、`sol_ssh_port`、`sol_ssh_user` 和设备要求的 `sol_ssh_command`。没有入口命令时，直接进入设备提供的 SSH 会话。SSH 认证由 OpenSSH 处理。SSH 会话正常退出时直接断开。配合 `--console` 时，日志只记录输出。

Dell XE9780 使用 `nodeconsole NODE --ssh --console` 自动进入 iDRAC 串口。默认 BMC 地址、账号和端口 22 下，仅对库存中标有 `sol_ssh_profile=dell-xe9780` 的主机或组生效，借助 `sshpass` 使用库存密码执行 `console com2`。自定义入口命令优先。单用 `--ssh` 保留普通 SSH 会话。

以 Supermicro HGX609 为例，运行 `nodeconsole HGX609 --ssh --console`，在 ATEN SMASH-CLP 的 `->` 提示符输入 `start /system1/sol1` 打开串口。按 `Ctrl-]` 断开。

Aivres HGX390 实测 SSH 登录进入 BMC 的管理命令行，内置帮助未列出串口入口。该节点的 IPMI SOL 配置已启用，可用默认 IPMI 后端 `nodeconsole HGX390`。

* `open`（默认）先 `sol deactivate` 再 `sol activate usesolkeepalive`
  （cipher 17，`-N 5 -R 5`），终端里直接接管一个节点的 SOL；多选时只用第一个。
* `close` 对所选节点并行 `sol deactivate`，逐行输出 `<node>: <line>`（无输出不打印）。
* `--console`（别名 `--interactive`）启用 pty 交互会话：JSON Lines 记录（`--log-file`
  / `--log-dir`，默认 `logs/`）、断线重连（`--reconnect-attempts`/`--reconnect-delay`）、
  `Ctrl-]` 本地断开。要求恰好一个节点且 stdin/stdout 为 TTY，否则以 rc 2 退出。

### 先 list，再只检查可达节点

```sh
./nodelist                             # 有哪些节点（聚合）
reachable=$(./nodeping --long cp[01-18] \
            | awk -F: '/pingable/{print $1}' | paste -sd, -)
./nodetemp "$reachable" --errors-only
```

### 选项

| 选项 | 含义 |
| --- | --- |
| `--inventory FILE` | inventory 文件（默认 `inventory.ini` 或 `$NODETOOLS_INVENTORY`） |
| `--group G` | 选择一个 inventory 组（可重复） |
| `--all` | 选择所有主机 |
| `--summary` | 每节点输出一行汇总（仅传感器命令） |
| `--errors-only` | 只打印非 OK 行 |
| `--jobs N` | 并行 worker 数（默认 18） |
| `--timeout S` | 单请求超时（默认 10） |
| `--action A` | 控制动作（位置参数的别名） |
| `--target C` / `--tolerance D` | `nodeinlet` 的期望进风温度（默认 25）与允许偏差（默认 5，即 20–30℃） |
| `--user` / `--password` | 覆盖 BMC 凭据 |
| `--ipmi-env` | 经 `IPMI_PASSWORD` 传 IPMI 密码（`ipmitool -E`） |
| `--console` / `--interactive` | `nodeconsole` 的 pty 交互会话（单节点） |
| `--cipher N` | `ipmitool -C` cipher（默认 17） |
| `--log-file` / `--log-dir` / `--no-log` | 交互会话日志路径/目录/关闭 |
| `--reconnect` / `--no-reconnect` | 断线后是否重连（`--console` 默认重连） |
| `--reconnect-attempts` / `--reconnect-delay` | 重连次数/间隔（默认 3 / 5s） |
| `--no-cache` | 跳过扫描映射缓存 |
| `--help-full` | 显示当前命令的完整帮助，包括简洁版隐藏的通用参数。 |
| `-x`, `--debug` | 在 stderr 显示后端、目标、用户名和请求状态。Redfish 和 IPMI 调试命令省略密码，复现时单独提供凭据。分享前检查日志。 |

## Inventory

从 `host.list` 新建或导入时，`Switch`、`NVSwitch`、`NVLSwitch` 均归入 `[nvswitch]`，
不依赖主机名包含 `-gpu-nvl-`。IB/SPX 交换机使用 `IBSwitch`/`SPXSwitch` 标签，归入 `[switch]`。
重新导入可为旧 `[switch]` 中角色未知的 NVSwitch 补上角色分组；默认只预览，
导入时直接写入目标文件。显式角色和地址冲突保留原配置。

`-x` 对计算托盘、NVSwitch 和电源架使用相同的 Redfish 调试输出。例如：

```text
[redfish:nvlsw-01] curl -k -s --user root:CHANGE_ME --globoff -L -H 'Accept: application/json' https://192.0.2.41/redfish/v1/Systems
[redfish:nvlsw-01] GET '/redfish/v1/Systems' HTTP 403
```

复制从 `curl` 开始的整行即可复现，也可在结尾加 `| jq`。密码和查询参数中的特殊字符会进行 shell 转义。


Ansible 风格 INI，见 `inventory.example.ini`。每台主机用 `host=` 带 BMC 地址。
凭据按角色划分，优先级 `[all:vars] < group:vars < 行内 key=value`：

| 角色 | 凭据变量 |
| --- | --- |
| compute Redfish | `bmc_username` (`bmc_user`) / `bmc_password` |
| compute IPMI | `ipmi_bmc_username` / `ipmi_bmc_password` |
| nvswitch | `nvswitch_bmc_user` / `nvswitch_bmc_password` |
| powershelf | `powershelf_bmc_user` / `powershelf_bmc_password` |

同一厂商可以有不同平台。`platform=hgx` 表示 B200/B300，`platform=nvl`
表示 GB200/GB300，`oem=dell` 指定厂商。HGX 示例保留 SMC/AVR 和 POD 分组，
NVL 示例为 Wistron 三类设备。自定义硬件组可用 `role=compute` 声明角色。角色也可以设为 `nvswitch`
或 `powershelf`。原有的三个同名角色组仍可自动识别角色。机器在多个组时，
后出现的组成员关系优先，行内设置优先于所有组。

不指定 `platform` 或 `oem` 时，由 BMC 自动识别。用
`./nodetools inventory show -i inventory.ini` 查看配置值，`auto` 表示交给自动识别。
用 `./nodevm --group dell_nvl` 查询 Dell NVL 虚拟介质。Dell NVL 的
挂载和推出需要已验证的机型适配，目前提供 Redfish 只读查询。

`generation=gb200` / `gb300`（HGX 可填 `b200` / `b300`）用于覆盖 BMC
型号识别，型号不明确时可省略。NVSwitch 和电源架按设备本身设置 OEM，
例如 `oem=nvidia` 和 `oem=liteon`。共享 BMC 时，可用 `system_id` 定位
电源控制系统，`manager_id` 定位日志管理器，`chassis_id` 限定机箱和传感器查询。
固件库存仍按 BMC 列出。未适配的机型尝试 Redfish 只读发现，写操作需要已验证的适配器。

`[nodehealth:defaults]` 设置运行默认值：`jobs`、`timeout`（单请求）、
`node_timeout`（含身份识别的整节点请求预算，默认 30 秒）。可用 `--node-timeout S` 覆盖 `node_timeout`；用完后
`nodefru`、`nodetask`、`nodebmc`、`nodefw`、传感器和状态查询，以及 `scan` 都可在命令行覆盖这两个值。扫描范围较大时，可按需提高 `--node-timeout`。

```sh
./nodefru 'HGX[390-394]' --timeout 20 --node-timeout 60
```

只读文本查询超时且没有取到值时，标准输出保留 `HGX390: NA` 这样的行，具体错误写入标准错误。批量中的其他节点继续查询，退出码仍表示有失败。CSV 和 JSON 保留各自的缺测格式。

`nodeping` 的 `--timeout` 是 `--ping-timeout` 的别名。交换机检查和监控的 `--timeout` 按每台交换机每轮计算。`redfish dump` 的 `--seconds` 也可写作 `--node-timeout`。`nodeconsole --timeout` 限制 SOL 清理请求，固件上传使用厂商专用时限。

Redfish 读响应设 `redfish_timeout`（秒），建连设 `redfish_connect_timeout`（秒）。
可以在 `[nodehealth:defaults]` 设置全局值，在 `[组名:vars]` 或某台主机行上覆盖。
读响应默认 8 秒，旧 inventory 的通用 `timeout` 仍可作为回退。建连默认 3 秒，且不超过
读响应超时。显式 `--timeout` 优先于 `redfish_timeout`，整节点预算仍由 `node_timeout` 控制。

从 `DeviceType Hostname BMC_IP` 的 hosts.list 生成初始文件：

```sh
./nodetools inventory import hosts.list passwd.sh
```

`inventory.ini` 含真实地址/凭据，已被 git 忽略。

固件列表是库存命令的默认输出。需要查硬件标识、GPU 序列号或最近的 BMC 任务时，可以指定查询类型。

```sh
./nodeinventory HGX390 --details
./nodeinventory HGX390 --gpu
./nodeinventory HGX390 --tasks
```

`nodefw show NODE` 是固件版本查询入口。`nodeinventory NODE` 保留原输出格式，继续支持 `--details`、`--gpu` 和 `--tasks`。

在 Supermicro 和 Aivres/KAYTUS 上，`nodebios NODE --set KEY=VALUE`
提交待生效设置。KR9288 的嵌套设置使用 `组.属性=值`。先用 `nodebios NODE`
确认属性名称和类型。提交后由操作者单独安排重启。

SMC HGX 的 `opt` 按 BIOS 能力选择 Intel 候选配置，不再限制为两个型号。
须完整支持 8 项目标属性及注册表允许值；新型号还须公布 BIOS 暂存路径。
还须确认 CPU 为 Intel；AMD 尚无对应 opt 配置，仍可用 `--set` 手动修改。
SMC NVL 不支持此配置。先预览，再按需暂存；不会自动重启。
通用适配不代表新型号已经过实机或性能验证。手动 `--set` 保持独立，不能与 `opt` 混用。

```bash
./nodebios NODE opt --dry-run
./nodebios NODE opt
./nodebios NODE --set SNC=Disabled
./nodebios NODE pending
```


Aivres/KAYTUS HGX 也提供 `nodebios NODE opt --dry-run` 和 `nodebios NODE opt`。
Intel 候选关闭 SNC、VMX 及硬件预取；AMD 设置 NPS1、关闭 SVM 和 L3 NUMA 拆分。
目标是每插槽一个 NUMA 域。所有目标须注册表确认可写及允许值，暂存后逐项回读，不自动重启。
已检查的 KR9288 / BMC 2.03.ef 缺少属性注册表，当前拒绝自动 opt；手动 `--set` 保留。
SPEC 来源和未验收范围见 [参考说明](docs/hardware/aivres/hgx/kr9288-x3/bios-profiles/README.md)。

### 按网卡设置网络启动优先级

```bash
./nodenetboot 'HGX[600-602]' list --type cx7
./nodenetboot 'HGX[600-602]' prefer --type cx7 --port 2 --dry-run
```

### Dell XE9780

先用 `nodenetboot NODE list` 查看实际槽位。例如 `nodenetboot NODE prefer --slot 6 --dry-run` 按物理端口号预览整张卡的 IPv4 优先顺序。去掉 `--dry-run` 暂存单机变更。指定 `--port` 可缩小范围，其他启动项保留原相对顺序。

预览后按需用 `nodebios NODE base` 或 `opt` 暂存 BIOS。用 `nodebios NODE pending` 和 `nodebios NODE apply --dry-run` 复核。仅 BIOS 变更执行 `nodebios NODE apply`。Settings 与 Current 不同时先核实完整顺序，再用 `--boot-order` 提供与 Settings 一致的逗号分隔标识符。旧 Settings 可能覆盖正确的当前顺序。用 `nodebios NODE jobs` 查任务。创建任务依赖 RACADM，不自动重启。另行重启后核对 BIOS、UEFI BootCurrent 和 BootOrder。


`list` 显示 BMC 能确认的型号、槽位、端口、PCI 地址和 UEFI 路径。可组合
`--type`、`--vendor`、`--slot`、`--port`、`--pci`、`--link`、`--mac` 和 `--uefi-path`。
字段没有可靠来源时显示 `-`。`prefer` 默认 IPv4，可用 `--family ipv6` 指定 IPv6，`--family all` 同时选择 IPv4 和 IPv6。
匹配多项时，整体提前并保留相对顺序。

Supermicro 的 `prefer` 调整 BIOS `UEFINetwork`，并在必要时把网络组移到硬盘前。
GBXX 使用持久 `BootOrder`，优先使用 BMC 公布的设置资源。整批预检通过后才提交，
提交后回读；重启由操作者另行执行。已有一次性或持续覆盖会在预览中提示。
旧 `pxe` 保留厂商动作，通用 IPMI 路径现在只设置一次性 PXE。

### BMC 任务、时钟和序列号

```bash
./nodetask HGX601
./nodetask HGX601 1
./nodebmc HGX601
./nodebmc HGX601 time
./nodebmc HGX601 time --set '2026-11-24T20:00:00+08:00'
./nodebmc HGX601 reset
./nodefru 'HGX[601-602]'
```

`nodetask` 查询 Redfish 任务状态和进度。`nodebmc` 默认查询 BMC 信息，`time` 查询时钟，`time --set` 在支持的 Redfish Manager 上写入时钟，`reset` 重启管理控制器。写入和重启每次仅接收一个节点。`nodefru` 只查询 System 序列号，必要时读取 IPMI 主 FRU 的产品序列号。

`nodetask` 默认列出 BMC 当前保留的全部任务，包括成功、失败和运行中的任务。用 `nodetask NODE ID` 或 `--task ID` 查看该任务的起止时间和 BMC 消息。BMC 清理任务记录后，旧 ID 可能返回找不到。

以上查询及 `nodefw` 的 `show`、`status`、`check` 支持节点范围。默认使用库存并行数，可用 `--jobs` 覆盖，节点完成后立即输出。

### 固件查询和升级

```bash
./nodefw show HGX601
./nodefw show 'HGX[600-602]'
./nodefw status HGX601
./nodefw check HGX601 bmc /path/to/official-bundle.zip
```

`show` 读取 Redfish 提供的 BIOS、BMC 及其他组件版本。`status` 查询 BMC 任务，
可用 `--task ID` 查指定任务。查询适用于提供相应 Redfish 资源的厂商。

`check` 核验目标、固件包和更新条件。首个升级适配器支持 Supermicro
SYS-822GS-NB3RT 的官方 BMC `01.12.05.00` 和 BIOS `2.0` 配套 ZIP。
要写入时将 `check` 换成 `update`。每次提交一个组件。批量提交使用 `update 'HGX[600-602]' bmc /path/to/official-bundle.zip --jobs 2`，`--jobs` 限制同时上传的节点数。
BIOS 要求配套 BMC 已就绪且主机已关机。同版本重刷需要 `--reflash`。
收到 `ACCEPTED` 后，用 `status` 确认任务完成，再用 `show` 回读版本。

### IPMI 风扇预设

内置固定 IPMI raw 序列集中在 `nodetools_runtime/fan-profiles.ini`，沿用已有 OEM 的
适用范围。需要动态读取、选择模式的厂商仍走各自的 OEM 适配器。

```bash
./nodefan NODE max --dry-run
./nodefan NODE max --fan-profiles ./local-fan-profiles.ini --dry-run
```

本地配置 `[profile:名称]` 须填写 `platform`、`oem`、`role` 和 BMC 报告的完整 `model`。
动作如 `auto` 或 `max`，每行写一条由空格分隔的十六进制或十进制 IPMI raw 序列。
显式选择本地文件时，目标须匹配其中的配置和动作。预览通过后，去掉 `--dry-run` 即可执行。

风扇 INI 的 `[DEFAULT]` 中，`ipmi_timeout = 8` 是每次 IPMI raw 等待回执的秒数
（`ipmitool -N`），`ipmi_retries` 对应 `-R`。单个 `[profile:名称]` 可以覆盖这两个值。
本地文件也可设置自己的 `[DEFAULT]`。`--timeout` 和 `--node-timeout` 仍分别限制
一次调用和整台节点的时间。

## 输出

传感器行是 `<node>: <field>,<field>,...`，与旧脚本一致，`grep -v ,OK` 仍可用：

```
<node>: <id>,<name>,<speed>,<health>     # fan
<node>: <id>,<health>,<reading>          # psu, temp
```

示例：

```
vdc1-pro2-t10-gpu-cp-01: Fan_1,Front_Fan_1,8500,OK
vdc1-pro2-t10-gpu-cp-01: PSU_1,OK,1318.8
```

`--summary` 输出 `<node>: <CAP>,<role>,total=N,OK=N,nonOK=N`。

信息命令不使用 CSV/汇总模型，直接原样打印 `<node>: <line>`（eventlog 的 BMC/HMC
分别带 `[BMC]`/`[HMC]` 前缀），见"信息命令"。

## 扫描与缓存

为每种设备选择一台 BMC 可达的代表机。下例的三个名称分别对应 compute tray、NVSwitch 和 power shelf，请换成实际 inventory 里的主机名。主机名用空格分隔。

```bash
./nodetools scan cp01 nvl01 pwr01 --timeout 5
```

只扫描点名的设备。`--timeout 5` 是单次请求的超时，每台扫描成功后会打印实际缓存文件路径。型号或固件不同的设备各选一台。

一个 GB200 BMC 会摊开几十个 chassis，哪个 chassis 有什么**因厂商而异且不一定声明**
（Wistron 暴露了 `Sensors` 集合，但其 chassis detail 从不列出），因此 `scan` 直接探测
集合端点，按 chassis 记录它暴露了多少 `Sensors`/`Fans`/`PowerSupplies`/
`Temperatures`，以及旧式 `Thermal`/`Power` 对象是否存在。缓存按厂商、制造商、型号、可读到的 BIOS/BMC 固件版本和显式 inventory 覆盖值匹配。同类型设备可复用同一份映射。文件位于 `${XDG_CACHE_HOME:-~/.cache}/nodetools/scan/`。

`fan`/`psu`/`temp` 读该映射，只遍历"能回答"的 chassis（实测 compute：`fan` 0.9s
vs 实时 11s，`psu` 8s vs 22s，`temp` 7s vs 17s）。没有映射时回退到实时发现，所以
事先什么都不做也能用。机器变动后重跑 `scan` 刷新（同机型扫任意一台即可），
`scan --clear` 删除该机型的模版。

## Redfish 快照与离线回放

在能访问 BMC 的机器上，选一台库存里的代表设备导出。每次命令只接收一个主机名，
默认最多同时发 4 个 GET 请求到这台 BMC。默认采集预算是 60 秒、最多 600 个请求。

```bash
./nodetools redfish dump cp01 --workers 4 --seconds 30 -o cp-snapshot.json
./nodetools redfish replay cp-snapshot.json nodebios
./nodetools redfish replay cp-snapshot.json nodefan check
```

快照记录资源路径、HTTP 状态和 JSON。到时间或请求上限时保留已采结果，并报告
未采路径数和传输错误数。可重复传入 `--path /redfish/v1/Systems/system/Bios`，
让待补采的路径优先进入队列。离线回放不读取现场 inventory，也不连接 BMC；
它会区分实采的 HTTP 404、采集失败和未采路径。IPMI、NVOS 和写操作仍需实机验证。

导出会遮盖常见凭据字段、序列号和地址，保留适配所需的资源 ID 和 OEM 结构。
分享文件前请检查厂商自定义字段和资源 ID 是否含现场信息。

## 采集原理

每个能力按后端阶梯依次尝试，返回第一个有数据的后端，因此一套实现覆盖所有 ODM：

* **fan** — `ThermalSubsystem/Fans` → `Thermal.Fans` → `Sensors`（名字过滤）→ IPMI
  `sdr type Fan`。
* **psu** — `PowerSubsystem/PowerSupplies` →（powershelf）Delta `AllSensors` →
  `Sensors` → IPMI `sdr type Power Supply`。
* **temp** — `Thermal.Temperatures` → `ThermalSubsystem/ThermalMetrics` →
  `TelemetryService/MetricReports` → `Sensors` → IPMI `sdr type Temperature`。

硬件识别分为三项：平台、OEM 和角色。HGX 对应 B200/B300，NVL 对应 GB200/GB300。两类平台都独立识别 OEM；NVL 的计算托盘、NVSwitch 和电源架仍按库存角色选择命令。`scan` 输出这三项。

库存可在主机行或组变量中设置 `platform=hgx` / `platform=nvl` 和 `oem=aivres` / `oem=compal` 等覆盖。省略时从 BMC 身份识别，平台还可根据主机名判断。OEM 适配器也在未扫描时选择。`--no-cache` 跳过扫描映射，仍读取 BMC 身份。

## 开发

通用层定义接口和流程，厂商目录实现差异；各厂商 NVL 机型独立维护完整 powershelf 适配。
源码使用 `nodetools_runtime/oem/vendors/<vendor>/generic|hgx|nvl`；
NVL 按 `gb200/gb300` 等型号组织 `compute_tray`、`nvswitch_tray`、`powershelf`。
资料见 `docs/hardware/<vendor>/<family>/<model>/`，同机型 BIOS 与 Redfish 样本放在一起。
后续开发遵循 [适配标准 v1.5](docs/BMC-ADAPTATION-STANDARD.md)。


架构、模块职责、采集阶梯设计，以及新增对象/ODM/传输的分步指南，见
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md)。

```sh
python3 -m pytest
```

## Bash 补全与常用短命令

执行一次 `./nodetools completion install`，再在当前 Bash 中加载：

```bash
source ~/.local/share/nodetools/completion.bash
```

后续登录的 Bash 会通过 `~/.profile` 加载。Tab 可补全子命令、动作、选项、
库存节点与分组、文件路径；补全过程不访问设备。

```bash
./nodetools inventory import hosts.list passwd.sh
./nodetools inventory show
./nodepower HGX001
./nodefan HGX001
./nodetemp HGX001
./nodebmc HGX001
./nodefw HGX001
```

凭据文件也可以叫 `password.sh`，文件名不限。需要其他输出文件时添加第三个
位置参数，例如 `inventory import hosts.list password.sh lab.ini`。
导入会同时写入主机和独立的 Redfish/IPMI 凭据，缺少目标文件时直接创建。

## Supported inventory platforms

Run `./nodetools inventory platforms` before configuring hosts. Use `--platform generic --examples` for HPE DL325 configuration. See [platform/model support and validation](docs/SUPPORTED_PLATFORMS.md) and [generic inventory example](inventory.example.ini).

HPE ProLiant DL380 Gen11（iLO 6 v1.80）已有独立实机样本和只读验收。
配置见 [inventory.example.ini](inventory.example.ini)，
能力和未验证范围见 [支持清单](docs/SUPPORTED_PLATFORMS.md)。
RemoteMedia HTTP/HTTPS 挂载/弹出、风扇 max/auto 均已独立实测通过。
该固件切换冷却模式会重置 iLO；风扇控制显式使用 `--node-timeout 210`，并验证配置及实际读数。

资料采集须先核对已有备份，仅针对影响所需功能验证的缺口补采；真机复测不自动扩大为全量导出。详见 [开发文档](docs/DEVELOPMENT.md)。

Aivres/KAYTUS `nodebios NODE opt --dry-run` 会列出逐项采用和未采用的原因；已支持 KR9288 / BIOS 04.00.07 在缺少固件选项说明时使用已知值映射。具体设置与 SPEC 来源见 [配置说明](docs/hardware/aivres/hgx/kr9288-x3/bios-profiles/README.md)。

[AMI MegaRAC 固件适配](nodetools_runtime/oem/vendors/ami/hgx.py)统一放在厂商适配目录；Redfish、IPMI、SSH 通信实现放在 `transport/`。

## NVSwitch 健康检查和 UPHY

使用清单中的 NVSwitch OS 账号。交换机需要 Python 3 和 NVUE。显式选择主机、`--group` 或 `--all`。多个节点使用 `--jobs` 控制并发。每台设备一次 SSH 连接，最多同时读取 4 个端口。

```bash
./nvswhc sw01 --check version,health,app,link,env,partition
./nvswhc sw01 --check logs,rip --since 24h --json
./nvswhc sw01 --details --errors-only
./nvswuphy sw01 status --details --errors-only
./nvswuphy sw01 enable --dry-run
```

默认巡检包含全部检查。`logs` 统计 NVLSM 的 IB_TIMEOUT 和 syslog 的 HealthNG，按交换机本地时间读取可用的轮转日志。`rip` 检查当前内核缓冲区，需要免交互的 sudo 权限。版本不一致会告警。可按节点配置 `nvswitch_expected_apps=nmx-controller,nmx-telemetry` 和 `nvswitch_acp_count=144`。未配置时只检查发现的应用和端口，无法判断末尾端口是否缺失。

UPHY 按端口读取，默认节点时限至少 300 秒，可用 `--node-timeout` 覆盖。`--timeout` 控制单次命令。未知项不计入关闭数量。异常、未知或失败时退出码为 1。

去掉 `--dry-run` 会对已确认关闭的端口执行配置、应用、保存和回读。预览只列出目标。写入前检查待应用差异，操作期间请避免其他人同时修改配置。失败后先检查设备状态，工具不会自动回滚、重置 GPU 或重启计算托盘。请核对对应固件的后续要求。

## IPMI over LAN 管理

`./nodebmc HOSTS ipmi` 用 Redfish 查询协议状态，支持分组和范围。
Dell PowerEdge XE9780 单机可用 `./nodebmc HOST ipmi --set enable` 或
`./nodebmc HOST ipmi --set disable`。开启前确认管理网络访问范围。
仅修改协议开关，保留权限上限，不重启。关闭后 IPMI 命令将无法连接。
开启后会查询电源状态，若验证失败，先回读开关，变更可能已经生效。
单节点默认 `nodepower` 查询失败后会尝试通过 Redfish 判断协议是否关闭。

## Dell PowerEdge XE9780

`nodemon node01 --gpu-details --json` 可在 iDRAC 提供 HGX 传感器时读取每张卡的 GPU 温度、HBM 温度和功耗。默认汇总保持原 CSV 格式，缺少 GPU 功耗时显示 `NA`。

`nodefan node01 max` 和 `nodefan node01 auto` 只调整 FanSpeedOffset，保留 ThermalProfile。成功表示配置已回读确认，转速可能仍在变化。可用 `nodefan node01` 核对实际转速。风扇控制默认单节点预算为 180 秒，可用 `--node-timeout` 覆盖。

旧清单的 dell 标签归入 compute，保留 DELL 分组。管理端执行 `scripts/ins-racadm.sh --check` 检查依赖。用 `nodebios node01 bf3-status` 查看网卡配置，用 `nodepsu node01 policy` 查询策略，用 `nodepsu node01 policy --help` 查看该节点可用的模式。`nodemon node01 --psu-policy` 追加策略和运行状态。
指定模式立即写入单台节点。例如 `nodepsu node01 policy nm` 开启模块冗余。`nodepsu node01 policy max --dry-run` 仅预览，去掉 `--dry-run` 会关闭冗余。详见[旧脚本对照](docs/DELL-XE9780.md)。
