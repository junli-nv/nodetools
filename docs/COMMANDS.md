# 命令参考

[快速开始](../README.md) · [支持范围](SUPPORTED_PLATFORMS.md)

## 运行命令

在仓库根目录运行 `./nodemacs smc-gpu01`。已安装命令行工具时，可使用 `nodemacs smc-gpu01` 或 `nodetools nodemacs smc-gpu01`。在其他目录运行时，用 `-i` 指定清单路径。

先用 `./nodelist -i inventory.example.ini --by-group` 离线查看示例分组。配置好 `inventory.ini` 后，下列两种写法在快速开始示例中均选中两台服务器。范围按名称展开，分组随清单成员变化。

```bash
./nodemacs 'smc-gpu[01-02]'
./nodemacs --group smc_hgx
```

## 清单导入与节点选择

### 清单来源与凭据

按整机厂商和平台分批导入。每行三列，依次为标签、主机名和 BMC 地址。厂商标签须与 `--oem` 一致。导入器只读取四项赋值，不执行脚本。保留已有地址和手工设置，导入后请检查冲突提示。

```text
PhysicalNode cp01 192.0.2.11
NVSwitch nvl01 192.0.2.41
PowerShelf pwr01 192.0.2.51
```

```bash
./gen_passwd.sh -o passwd.sh
# Replace placeholders in passwd.sh before importing.
./nodetools inventory import hosts.list passwd.sh inventory.generated.ini --oem smc --platform nvl --gpu gb300
./nodetools inventory show inventory.generated.ini
```

使用 BCM 时，`./gen_hosts.sh -o hosts.bcm.list` 导出 PhysicalNode、NVSwitch 和 PowerShelf。HGX 或 Generic 用 `./gen_hosts.sh --compute-only -o hosts.bcm.list`，只查询全部 PhysicalNode。成功导出会替换目标文件。导入前检查导出结果，按厂商、平台、GPU 和凭据拆成各批次的 `hosts.list`。

`gen_passwd.sh` 创建权限为 0600 的模板，已有文件不会覆盖。替换密码占位符。IPMI 两项默认引用 BMC 凭据，账号不同时单独填写。导入器拒绝含 `#` 或首尾空白的值。导入会创建或合并目标文件，默认 `inventory.ini`，权限为 0600。

### 分组和帮助

统一使用 [inventory.example.ini](../inventory.example.ini)。其中按厂商和代表机型分组，包含 NVL 三角色、独立凭据及查询示例。复制为 inventory.ini，只保留需要的机型并替换占位符。
使用主机列表和凭据文件直接导入。旧 SMC/AVR 标签会保留为可用 --group 选中的组。
纯分组可用 HGX[531-602] 这样的范围引用库存中已定义的节点。

```bash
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

`ibswhc` 和 `ibswmon` 只接受 `[ibswitch]`，`spxswhc` 和 `spxswmon` 只接受 `[spxswitch]`。
将旧 `[switch]` 按类型拆分，在各组的 `:vars` 中将 `ssh_user` 改为 `os_username`。
`host` 是管理地址，可用 `ssh_host` 覆盖。密码登录优先使用 `os_password`，其次使用 `SSHPASS`，两者都未设置时使用 SSH 密钥。切换到其他 `--user` 时跳过清单密码。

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
### 迁移旧清单

先私密备份。将 bmc_user 改为 bmc_username，generation 改为 gpu。带角色前缀的 BMC 凭据移入对应组的变量区，使用 bmc_username 和 bmc_password。计算节点组显式配置 ipmi_bmc_username 和 ipmi_bmc_password，仅在账号共用时复用凭据；NVSwitch 和电源架可省略整对 IPMI 字段。NVL 使用整柜厂商并按组指定 role，移除冲突的行内覆盖。替换前使用 ./nodelist -i candidate.ini --long 逐条核对原主机名、角色和地址。

## 命令

传感器和角色状态命令名 = 前缀 + 对象：`node` = compute tray，`nvsw` = NVSwitch，
`ps` = power shelf。GBXX 三个前缀都要；BXX 只用 `node*`。

计算节点 `nodefan` 默认每节点一行列出转速。接入时按机型固定 `nodefan` 显示单位。默认 RPM，确认仅提供 PWM 或百分比的机型声明 `fan_display_unit = "%"`。RPM 缺失时显示 NA 或明确报错，即使仍有 PWM 也不切换单位。禁止把 PWM 或百分比换算成 RPM。`nodefan NODE --details` 按编号、名称、数值、单位、健康状态列出全部通道（含 PWM）。保留零转速和缺失值的区别。健康检查、汇总和 JSON 保留全部通道。`check` 逐风扇显示健康状态，配合 `--errors-only` 可只看异常。`auto` 和 `max` 由 OEM 适配器处理，Netweb 的 `low` 和 `opt` 分别固定为 50% 和 80% PWM。用各工具的 `--help` 查看动作含义，通用参数见下文。

`nodemon` 所有计算节点的 CSV 统一输出 TIMESTAMP,NODE,MODEL,INLET_C,POWER_W,GPU_W,FAN_MIN,FAN_MAX，单位为 °C、W、RPM。SMC B300 和 B200（SYS-822GS-NBRT，BMC 01.07.07.00）均已实测可读取 GPU 总功耗。所有厂商的 CSV 读数均四舍五入到整数。所有监控读数无有效值时均显示 NA，不单独打印缺值提示。混合批次使用同一表头。逐路供电请用 nodepsu。支持 --count、--interval 和 --json。

Lenovo GB300 历史传感器记录中的 `PSU_79_W` 和 `PSU_84_W` 是 BMC 的 HSC0 和 HSC1 功耗读数。整机瞬时功耗缺测时，`POWER_NODE_W` 使用 BMC 报告的机箱平均功耗，JSON 会标记 `aggregation: average`。

```bash
./nodemon 'HGX[390,474]'
./nodemon 'HGX[390,474]' --interval 10 --count 6 --format json
```

只上报电流的单相 PSU 可以用现场电压和功率因数估算。示例中的 230 V 和 0.95 要换成现场参数。

```bash
./nodemon HGX390 --psu-voltage 230 --psu-power-factor 0.95
```

也可在 inventory 的主机或组变量中设置 PSU 输入电压 `psu_input_volts` 和功率因数 `psu_input_power_factor`。命令行参数覆盖 inventory。实测输入电压和功率因数优先。


PSU 默认输出 `ID,Health,Reading`。用 `nodepsu aivres01 --details` 查看名称、厂商、型号、固件、健康状态、输入功率（W）和输出功率（W）。未提供的字段显示 `NA`。
只读传感器查询按 Ctrl-C 立即退出，返回退出码 130。

```
# 传感器
nodefan  <noderange> [status|check|auto|max|low|opt]
nodepsu  <noderange> [status|check] [--details]
nodepsu  <noderange> policy [MODE] [--dry-run]
nodetemp <noderange>
nodemon  <noderange> [--count N] [--interval SEC] [--format csv|json|text]
nodemon  <node> {trace|history|average}
nodeinlet <noderange> [check] [--target C] [--tolerance D]
nvswpsu  <noderange> [status|check]
nvswtemp <noderange>
psfan    <noderange> [status|check|auto|max]
pspsu    <noderange> [status|check]
pstemp   <noderange>

# 信息
nodepower    <noderange> [status|on|off|shutdown|cycle|reset|reseat]
nodeeventlog <noderange> [status|bmc|hmc|alarm|clear]
nodeinventory <noderange>
nvswpower    <noderange> [status|on|off|cycle]
nvsweventlog <noderange> [status|bmc|clear]
nvswinventory <noderange>
pspower      <noderange> [status|on|off|cycle|reset|reseat]
pseventlog   <noderange> [status|clear]
psinventory  <noderange>

# 启动（仅 compute）
nodeboot      <noderange> {pxe|disk|bios|cdrom|clear} [--backend ipmi|redfish] [--mode auto|uefi|legacy] [--persistent]
nodebootorder <noderange>
nodenetboot   <noderange> [list|status|pxe]
nodenetboot   <noderange> prefer <NIC selector> [--family ipv4|ipv6|all] [--dry-run]
nodemacs      <noderange>
nodebios      <noderange> [status|pending|base|opt|jobs|apply|bf3-status|bf3]
nodebios      <noderange> --set KEY=VALUE [--set KEY=VALUE ...]
nodevm        <noderange> [status|enable|umount|eject|stop|media|lic] [URL]
nodevm        <noderange> {mount|insert|diagnose} URL

# 控制台（仅 compute）
nodeconsole   <noderange> [open|close]        # SOL 串口控制台

# 通用
nodelist [selector] [--long | --by-group]
nodeping [selector] [--long] [--ping-timeout S]
nodetools scan <host> [<host> ...] [--timeout S] [--clear]
nodetools inventory import HOSTS_LIST PASSWD_FILE [INVENTORY] --oem OEM --platform PLATFORM [--gpu GPU]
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

这组命令统一提供电源、日志和固件信息入口。厂商协议由 OEM 适配器实现：

* **power** — `nodepower` 默认使用 IPMI。`shutdown` 请求正常关机（IPMI `soft` / Redfish `GracefulShutdown`），`off` 请求强制断电。加 `--backend redfish` 使用 Redfish。`reseat` 使用厂商专用实现。为节点指定 `system_id` 或多个节点共用 BMC 时，普通电源写操作需用 Redfish。
  Dell XE9780 的 `nodepower <节点> reseat` 仅在主机已关机时请求 Virtual AC Cycle，结束后保持关机。iDRAC 可能暂时离线，受理后请核查实际状态，避免重复提交。
  Lenovo HGX 的 reseat 用 OneCLI 执行交流断电循环。管理端运行 nodetools_runtime/oem/vendors/lenovo/hgx/ins-onecli.sh --check，使用 --install [ARCHIVE] 在线或从本地安装官方 Linux x86_64 5.5.0 包到 /opt/lenovo/onecli。优先使用 PATH 中的 onecli。有权读取进程参数的用户可看到 BMC 凭据。重试前先核对电源状态。此次迁移按原有已验证实现完成源码对照和离线回归；未新增真机写入记录。

  IPMI 状态查询遇到瞬时通信故障时最多尝试 3 次，遵守原单次超时和剩余节点预算。认证或权限错误、电源写操作不重试。显式 IPMI 不自动切换协议。可用 `./nodepower 'HGX[390-443]' status --backend redfish` 对比；旧 `nodepower.avr` 状态查询也使用 Redfish。
  `nvswpower`/`pspower` 是 NVIDIA 专有基础设施，默认固定走 Redfish 复位
  （`Systems/System_0` 的 `ComputerSystem.Reset`）。
  旧 `compal/nvswpower.cpl` 和 `netweb/nvswpower.nw` 属于 HGX，分别使用
  `nodepower NODE ACTION --backend redfish` 访问 `Systems/Self` 和 `Systems/System_0`；
  Compal 的 `nodepower NODE reseat` 保留 `FullPowerCycle`。这些旧文件不作为 NVL 支持证据。
  通用 NVSwitch 适配器将 `cycle` 映射为 `PowerCycle`。使用资源选择器的 NVSwitch
  通过发现型适配器读取 `status`，包括 GB300 站点中指定 `System_0` 的配置。
  `nodepower status` 将 Redfish 和 IPMI 的状态统一为 `On`、`Off` 等值，状态缺失时显示 `N/A`。 Redfish 只读时，若多个 Systems 条目中只有一个主机报告有效电源状态，可自动选中该主机。
* **eventlog** — `nodeeventlog` 默认读 `[HMC]`（`HGX_Baseboard_0` EventLog），
  `bmc` 读 `[BMC]`（IPMI SEL），`clear` 清 BMC/HMC 日志；各 OEM 覆盖各自的 Sol/
  PlatformLog/BIOS 集合。
* **inventory** — 读 `UpdateService/FirmwareInventory`（compute 行 `name:Id Version`，
  nvsw/ps 行 `name: Id Version`；AMI/BYD/GIGABYTE/DGX/Lenovo 各自覆盖）。

### 启动命令（boot / bootorder / netboot / macs / bios / vm）

以下命令适用于计算节点。可用操作取决于机型和固件。

* **boot** — `nodeboot` 默认用 IPMI 设置下次启动设备，必须显式指定启动动作，加 `--backend redfish` 则使用 Redfish `Once`。为节点指定 `system_id` 或多个节点共用 BMC 时，写操作需用 Redfish。两种后端各自报告失败。
  Dell XE9780 挂载 ISO 后，直接运行 nodeboot NODE cdrom。默认使用 iDRAC VCD-DVD 单次启动并核对永久顺序。显式指定后端仍走对应的标准接口。
  对 `pxe`、`disk` 和 `cdrom`，默认 `--mode auto` 保留厂商启动流程。可用 `nodeboot smc01 pxe --mode uefi` 或 `nodeboot smc01 disk --mode legacy` 强制指定模式。Dell XE9780 指定模式后跳过 iDRAC 自动选择虚拟光驱的流程。例如 `nodeboot dell01 cdrom --mode uefi --backend redfish` 使用标准 Redfish 光驱覆盖。指定模式仅作用于启动覆盖，包括 `--persistent`，保留 BIOS 永久启动模式。`bios` 和 `clear` 拒绝强制模式。
  自动模式下，IPMI 仅在节点或厂商适配器确认 UEFI 模式时为 `pxe`、`disk`、`cdrom` 添加 `options=efiboot`。Legacy 和未知模式省略该选项。`bios` 统一使用 `chassis bootdev bios`，回读标志为 `80 18`。每次写入成功后，使用 `bootparam get 5` 校验有效位、一次性标志、启动模式和目标。校验失败时，先核查 BMC 状态再重启。实际启动结果以控制台为准。
  Redfish 独立使用 `Once` 和 `BiosSetup`。Supermicro SYS-822GS-NB3RT 仅在该请求中额外指定 `BootSourceOverrideMode=Legacy`，保留永久 UEFI 启动配置。
  显式指定 --backend redfish 后，pxe、disk 和 cdrom 可加 --persistent 持续覆盖，直到执行 nodeboot NODE clear --backend redfish。clear 也能取消尚未使用的一次性覆盖。bios 只允许一次。命令不改 BootOrder，不自动重启。
* **bootorder** — `nodebootorder`：读 `BootOptions` 与 `Systems/<id>` 的
  `Boot/BootOrder`，逐项打印 `Id`/`DisplayName`/`UefiDevicePath`。
* **netboot** — `nodenetboot`：默认和 `status` 只读列出 PXE 项。`prefer` 按网卡特征设置持久优先级。KAYTUS KR9288 的 `status` 同时显示当前和待生效的 PXE 顺序。
* **macs** — `nodemacs smc01` 按厂商返回顺序列出接口，保留 BMC 提供的未连接端口和管理接口。输出字段随机型而异。
* **bios** — 用 `nodebios smc01 status` 查看生效值，用 `nodebios smc01 pending` 查看待应用值。对受支持的 CPU，`nodebios smc01 opt` 写入优化预设，主机保持运行。单独修改选项用 `nodebios HOST --set KEY=VALUE`，多个选项重复指定 `--set`。
  执行 `base` 前先确认重启行为。部分 Aivres 机型可能立即重启。Dell XE9780 用 `jobs` 查询配置任务，用 `apply` 调度待应用设置，主机保持运行。
* **vm** — 挂载前用 `nodevm HOST status` 查看状态。`nodevm smc01 diagnose URL` 检查 HTTP/HTTPS 访问路径，保持挂载状态不变。用 `nodevm HOST mount URL` 挂载镜像。
  仅显式支持的机型允许写入。NVIDIA NVL/AMI（动态发现 `BMC_ID`/VMI，走
  `AMIVirtualMedia.EnableRMedia` + `VirtualMedia.InsertMedia`）；Compal/Netweb/
  Aivres/SMC/Dell 各自实现（Dell 走 `racadm remoteimage`）。`image` 支持 `smb://`
  （Compal/Netweb/GBXX）、`http://`（SMC/Dell）、`nfs://`（Aivres），`--vm-user`/
  `--vm-password` 覆盖 SMB 凭据。
  HPE DL380 Gen11 仅挂载一张光盘时，直接运行 `nodevm dl380 eject`。该机型不支持 stop。
  `mount URL` 是统一挂载入口，`insert URL` 与它等价。AMI、Compal、Netweb 和 Dell
  先启用远程媒体再插入。Aivres 传 NFS ISO URL，先挂载其目录再插入该 ISO；
  `eject` 也须指定该 URL。SMC 直接插入。`status` 查询当前状态。
  Compal 正常弹出失败后可显式执行 `stop [URL]`，调用专用停止接口。Netweb 的
  `stop [URL]` 使用标准弹出接口，按 BMC 报告的完整 URL 匹配目标。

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
| `--help` / `--help-zh` | 显示英文或中文简明帮助。 |
| `--help-full` / `--help-full-zh` | 显示当前命令的完整帮助，包括简洁版隐藏的通用参数。 |
| `-x`, `--debug` | 在 stderr 显示后端、目标、用户名和请求状态。stderr 连接终端时，Redfish curl 命令包含 BMC 登录密码，可从 `curl` 开始复制执行。终端记录和 Shell 历史可能保存密码。重定向 stderr 或使用 IPMI 时省略密码。 |

## Inventory

每台 BMC 设备都要指定整机厂商 `oem` 和 `platform`。平台可选 `generic`、`hgx`、`nvl`。Generic 和 HGX 默认 compute。NVL 须指定 `role=compute`、`role=nvswitch` 或 `role=powershelf`。组名和主机名自定。单机设置优先于组设置，组设置优先于 `[all:vars]`。

建议填写可选字段 `gpu`，例如 `b300`、`l20`、`rtx` 或自定义名称。`platform` 单独决定架构。按 `oem + platform + gpu` 匹配登记的实现，未匹配时走该架构的通用路径。Dell XE9780 使用 `oem=dell`、`platform=hgx`、`gpu=b300`。导入时可传 `--gpu b300`。不要在清单中填写 `system_model`、`generation` 或 `product_vendor`。


计算节点须显式填写 Redfish 与 IPMI 两套凭据，即使相同；NVSwitch 和电源架可省略整对 IPMI 字段，填写时须成对。NVOS/OS SSH 使用独立的 `os_user`、`os_password`。旧文件将 `bmc_user` 改为 `bmc_username`，`generation` 改为 `gpu`，删除 `system_model`、`model`、`product_vendor`；NVL 保留 `platform=nvl`、整机厂商 `oem` 和明确的 `role`。请先备份并校验独立候选文件，再切换。下面是计算节点组凭据示例。

```ini
[compute:vars]
bmc_username=root
bmc_password=CHANGE_ME
ipmi_bmc_username=root
ipmi_bmc_password=CHANGE_ME
```

`system_id` 定位电源控制系统，`manager_id` 定位日志管理器，`chassis_id` 限定机箱和传感器查询；电源架的 `nodefru` 也优先读取显式选定机箱的序列号。
固件库存仍按 BMC 列出。未适配的机型尝试 Redfish 只读发现，写操作需要已验证的适配器。

`[nodehealth:defaults]` 设置运行默认值：`jobs`、`timeout`（单请求）、
`node_timeout`（含身份识别的整节点请求预算，默认 30 秒）。可用 `--node-timeout S` 覆盖 `node_timeout`；
`nodefru`、`nodetask`、`nodebmc`、`nodefw`、传感器和状态查询，以及 `scan` 都可在命令行覆盖这两个值。扫描范围较大时，可按需提高 `--node-timeout`。

```sh
./nodefru 'HGX[390-394]' --timeout 20 --node-timeout 60
```

只读文本查询超时且没有取到值时，标准输出保留 `HGX390: NA` 这样的行，具体错误写入标准错误。批量中的其他节点继续查询，退出码仍表示有失败。CSV 和 JSON 保留各自的缺测格式。

`nodeping --long` 和 `nodeping --json` 按节点完成顺序逐条输出。默认汇总模式等待全部节点完成。

`nodeping` 的 `--timeout` 是 `--ping-timeout` 的别名。交换机检查和监控的 `--timeout` 按每台交换机每轮计算。`redfish dump` 的 `--seconds` 也可写作 `--node-timeout`。`nodeconsole --timeout` 限制 SOL 清理请求，固件上传使用厂商专用时限。

Redfish 读响应设 `redfish_timeout`（秒），建连设 `redfish_connect_timeout`（秒）。
可以在 `[nodehealth:defaults]` 设置全局值，在 `[组名:vars]` 或某台主机行上覆盖。
读响应默认 8 秒，旧 inventory 的通用 `timeout` 仍可作为回退。建连默认 3 秒，且不超过
读响应超时。显式 `--timeout` 优先于 `redfish_timeout`，整节点预算仍由 `node_timeout` 控制。

`inventory.ini` 含真实地址/凭据，已被 git 忽略。

固件列表是库存命令的默认输出。需要查硬件标识、GPU 序列号或最近的 BMC 任务时，可以指定查询类型。

```sh
./nodeinventory HGX390 --details
./nodeinventory HGX390 --gpu
./nodeinventory HGX390 --tasks
```

`nodefw show NODE` 是固件版本查询入口。`nodeinventory NODE` 保留原输出格式，继续支持 `--details`、`--gpu` 和 `--tasks`。DGX 的 `--sensors` 导出完整 MetricReports，按旧实现排除 `NvidiaNMMetrics_0`。

DGX B300（Xeon 6776P、BIOS 01.00.08）支持手动暂存 Registry 允许的可写枚举值。
`./nodebios dgx-02 --set PctEnable=Disable` 只提交 PCT 开关，随后自动回读。
用 `./nodebios dgx-02 pending | grep PctEnable` 核对暂存值。待生效视图可能包含未变化的属性。
单独安排重启后，用 `./nodebios dgx-02 status | grep PctEnable` 确认生效。恢复时设置 `PctEnable=Enable`。
同一属性已有冲突的暂存值时命令会拒绝覆盖。`--set` 不支持 `--dry-run`，`base` 和 `opt` 仍仅支持预览。
DGX B300 的 `base --dry-run` 目标为关闭 PCT、关闭 VMX、开启 NUMA、关闭虚拟 NUMA。`opt --dry-run` 的 PCT 目标为开启。两者按 Redfish 值比较，出现差异时先在 Linux 核实，避免重复写入。

在 Supermicro 和 Aivres/KAYTUS 上，`nodebios NODE --set KEY=VALUE`
提交待生效设置。KR9288 的嵌套设置使用 `组.属性=值`。先用 `nodebios NODE`
确认属性名称和类型。提交后由操作者单独安排重启。

SMC HGX 的 `opt` 按 BIOS 能力选择 Intel 候选配置，不再限制为两个型号。
固件须支持全部五项目标属性及对应取值。新型号还须公布 BIOS 暂存路径。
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
Intel 关闭 SNC 和 VMX，开启 NUMA。AMD 设置 NPS1，关闭 SVM 和 L3 NUMA 拆分。
仅 Intel KR9288-X3-A0-F0-01、BIOS 04.00.07 将 Hardware Prefetcher 设为 Enabled、KTI Prefetch 设为 Auto。
其他型号或固件保留这两项的现值。无法确认支持的可选项逐项提示并跳过。
重启前核对暂存值。手动调整请单独使用 `--set`。验证范围见[开发指南](DEVELOPMENT.md#aivres--kaytus-bios-opt)。
SPEC 来源和未验收范围见 [参考说明](hardware/aivres/hgx/kr9288-x3/bios-profiles/README.md)。

### 按网卡设置网络启动优先级

```bash
./nodenetboot smc01 list --type cx7
./nodebootorder smc01
./nodenetboot smc01 prefer --type cx7 --port 2 --dry-run
```

### Dell XE9780

先用 `nodenetboot NODE list` 查看实际槽位。例如 `nodenetboot NODE prefer --slot 6 --dry-run` 按物理端口号预览整张卡的 IPv4 优先顺序。批量预览 `./nodenetboot dell01,dell02 prefer --slot 6 --dry-run`。去掉 `--dry-run` 后先整批预检，再按节点并发处理。预检失败整批不写，执行失败不回滚其他节点。XE9780 的 Intel BIOS 预设按注册表校验，遇到无关 Pending 会停止。指定 `--port` 可缩小范围，其他启动项保留原相对顺序。

预览后按需用 `nodebios NODE base` 或 `opt` 暂存 BIOS。用 `nodebios NODE pending` 和 `nodebios NODE apply --dry-run` 复核。仅 BIOS 变更执行 `nodebios NODE apply`。Settings 与 Current 不同时先核实完整顺序，再用 `--boot-order` 提供与 Settings 一致的逗号分隔标识符。旧 Settings 可能覆盖正确的当前顺序。用 `nodebios NODE jobs` 查任务。创建任务依赖 RACADM，不自动重启。另行重启后核对 BIOS、UEFI BootCurrent 和 BootOrder。

XE9780 批量提交前用 `./nodebios dell01,dell02 apply --dry-run` 逐台核对。确认后执行 `./nodebios dell01,dell02 apply --jobs 64`。默认并发取清单 jobs，缺省 18。重复管理地址跳过并报错。失败节点不阻止其他节点，整批返回非零，已提交作业保留。见 [Dell 场景](../userguide/DELL-XE9780.md#已有-bios-暂存配置时如何提交)。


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

`nodetask` 查询 Redfish 任务状态和进度。`nodebmc` 默认查询 BMC 信息，`time` 查询时钟，`time --set` 在支持的 Redfish Manager 上写入时钟，`reset` 重启管理控制器。设置时钟和重启 BMC 每次仅接收一个节点。IPMI 开关支持批量操作。`nodefru` 只查询 System 序列号，必要时读取 IPMI 主 FRU 的产品序列号。

Dell XE9780 支持按作业编号撤销待执行的作业。先用 nodetask dell01 JID_123456 cancel --dry-run 预览，确认后去掉 --dry-run。撤销 BIOS 作业可能清除待生效设置。

仅 Dell XE9780。用 `nodetask dell01 --clear-all --dry-run` 查看整个队列。确认所有作业都可清除后，运行 `nodetask dell01 --clear-all --force`。需要 RACADM，仅接受单节点，可能中断运行中的作业并清除历史记录。等待 120 秒后重新预览，核实结果再提交新作业。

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

### HGX 旧功能的统一入口

以下操作沿用旧 HGX 实现的厂商范围。迁移依据与差异见[旧功能对照](OEM-CROSSWALK.md#hgx-current)。

| 功能 | 入口与语义 |
| --- | --- |
| Aivres 告警日志 | `nodeeventlog NODE alarm` 读取 `LogServices/Alarms/Entries`。 |
| Compal 日志 | 默认 `nodeeventlog NODE` 导出完整 Web SEL；`bmc` 读 Redfish SEL，`hmc` 读 DecodedLog。 |
| Dell BF3 NIC 模式 | `nodebios NODE bf3-status` 查询；`bf3 --dry-run` 预览；`bf3` 设置 Offload Engine 并为每个 NIC 创建任务。 |
| Lenovo BF3 端口配置 | `bf3-status` 查询六项设置；`bf3 --dry-run` 预览；`bf3` 暂存 Slot2 的两个端口设置。 |
| DGX 全部指标 | `nodeinventory NODE --sensors`。 |
| 指定控制器重启 | `nodebmc NODE reset --manager-id HGX_BMC --reset-type ForceRestart`；只操作明确选择且公布对应动作的 Manager。 |

BF3 暂存、任务提交和生效分别核对，重启由操作者单独安排。

带外账号使用 `nodebmc NODE account OPERATION ACCOUNT VALUE`，直接访问 BMC。
`nodeos NODE bmc ...` 继续用于通过主机 OS 管理账号。

| HGX 厂商 | 带外操作 | 实现 |
| --- | --- | --- |
| SMC | `list`、`add USER PASSWORD`、`delete USER`、`check USER PASSWORD` | Redfish AccountService；添加管理员并启用 Redfish/IPMI。 |
| Aivres/KAYTUS | 同上 | Redfish 列举；IPMI 通道 1 配置账号、权限和 SOL。 |
| Lenovo | `list`、`add USER PASSWORD`、`check USER PASSWORD` | OneCLI 配置四种访问协议，IPMI 验证；不依赖主机 OS。 |
| Dell | `list [ID]`, `role ACCOUNT [Administrator]`, `password ACCOUNT PASSWORD` | 用户名或数字 ID。管理员设置补齐 IPMI 管理员权限和 SOL，不启用禁用账号。同值密码也提交一次，分别验证 Redfish 和 IPMI。IPMI 失败时密码可能已生效。不改清单。密码可能出现在进程列表和 Shell 历史。 |
| DGX | `list`、`add USER PASSWORD`、`password USER PASSWORD`、`check USER PASSWORD` | Redfish；新账号角色保留旧实现的 Operator。 |

```bash
./nodebmc smc01 account list
./nodebmc smc01 account add operator 'NEW_PASSWORD'
./nodebmc smc01 account check operator 'NEW_PASSWORD'
./nodebmc smc01 account delete operator
./nodebmc dell01 account list
./nodebmc dell01 account role root Administrator
./nodebmc dell01 account password root 'NEW_PASSWORD'
```

密码由操作者提供，示例中的占位值须替换。账号读写均支持节点范围，例如 `./nodebmc "$NODELIST" account role root Administrator`。并发数优先使用 `--jobs N`，其次使用清单 jobs，未设置时为 18。批量写入拒绝重复的 BMC 地址。失败时报告已完成步骤，先检查状态再决定重试。

DGX B100/B200 固件更新保留 `nvfwupd` 路径，HGX 和主板使用各自官方包及 JSON 配置。
`check` 只做预检，`update` 才执行更新；生效和重启单独安排。

```bash
./nodefw dgx01 check hgx gpu-tray.fwpkg --config gpu-tray.json
./nodefw dgx01 update hgx gpu-tray.fwpkg --config gpu-tray.json
./nodefw dgx01 check mb motherboard.fwpkg --config motherboard.json
./nodefw dgx01 update mb motherboard.fwpkg --config motherboard.json
```

### IPMI 风扇预设

HGX 和 NVL 的内置 IPMI raw 参数、动作顺序和回读步骤保存在各自 OEM 适配器。
AMI、BYD、Compal、Gigabyte、Netweb 和 DGX 分别维护控制配置；
SMC、Aivres、Lenovo 和 Dell 保留各自控制流程。公共层负责预览、预算和传输执行。
NVL 的 NVIDIA、Wistron 和 Lenovo GB300 也由各自厂商实现维护。
仓库不再提供集中式 `fan-profiles.ini`。显式 `--fan-profiles FILE` 仍可读取本地模型配置，
默认 `ipmi_timeout=8`、`ipmi_retries=1`，可在文件或单个配置中覆盖。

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

### 主机与 BMC MAC

`nodemacs NODE` 按厂商格式显示网卡和端口 MAC，并保留原默认范围中的 BMC 接口。按设备返回顺序显示，不排序、不去重、不按 Up/Down 筛选。SMC 保留接口编号、名称、描述、MAC、链路和速率；Aivres/KAYTUS 保留 BDF、VendorId、MAC、链路、速率、型号、槽位和网络类型，管理接口使用对应字段。各厂商自行维护查询与格式。

DGX B300 的 nodemacs 仅查询主机和 BMC 的 EthernetInterfaces。主机输出接口 ID、MAC、UEFI 路径，BMC 输出接口 ID 和永久 MAC。保留虚拟接口和断链端口，不查询 InfiniBand 或 PCIe 详情。

Wistron GB300 的 nodemacs 按设备顺序读取 Redfish BootOptions 和 Manager EthernetInterfaces。未上报的 MAC 显示 NA，不访问主机操作系统。

```bash
./nodemacs smc-gpu02
./nodemacs 'HGX[390-394]'
```

Dell XE9780 使用 `接口编号,MAC,UEFI路径,链路,速率` 五列 CSV；UEFI 路径含逗号时使用引号。SMC GB300 先按 BootOptions 顺序显示 `OS,启动项,MAC,PCI位置,名称,完整UEFI路径`，再按管理接口顺序显示 `BMC,接口ID,MAC`，保留断链口和 USB 接口。`nodebootorder` 按当前启动顺序显示编号、名称和路径。两条命令都只访问 BMC。

### Gigabyte B300 与 GB300 风扇

| 范围 | 库存配置 | 实现依据 |
| --- | --- | --- |
| B300 HGX | `oem=gigabyte platform=hgx gpu=b300` | 用户提供的 Gigabyte RD 风扇操作回复。 |
| GB300 compute tray | `oem=gigabyte platform=nvl gpu=gb300 role=compute` | 用户校正的旧风扇实现；其余计算托盘行为复用 NVIDIA NVL。 |

两者分别维护 OEM 配置，当前 `auto` 和 `max` 的字节值相同。回复中的十进制 `64`
对应 `0x40`，Duty 的 `0xff` 表示满速。`max` 将全部 BMC 风扇置于手动满速；
需要恢复 FSC 时显式执行 `auto`。

```bash
./nodefan giga-b300-01 max --dry-run
./nodefan giga-b300-01 max
./nodefan giga-b300-01 auto
./nodefan giga-gb300-01 max --dry-run
./nodefan giga-gb300-01 max
./nodefan giga-gb300-01 auto
```

`auto`：`raw 0x2e 0x10 0x0a 0x3c 0 64 0 0 0`。
`max`：`raw 0x2e 0x10 0x0a 0x3c 0 64 1 0xff 0xff`。
厂商定义手动 Duty 范围为 `0x00`–`0xff`；现有命令提供 auto/max，不新增任意 Duty 接口。
B300 资料未提供整机型号或固件版本；本次依据厂商回复做离线回归。
GB300 的旧风扇实测结论保留原范围，其他计算托盘功能的复用不增加硬件认证。
其他 Gigabyte HGX 型号和 GB200 不自动继承这些风扇写操作。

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
指定优先采集的必需资源。必需资源未采到、请求失败、响应无效或集合分页不完整时，
命令保存部分快照，逐项报告 URI 和原因，返回 1。快照中的 capture.required_paths
和 capture.required_failures 分别记录必需路径和失败原因。可选资源缺失不改变退出码。
预算耗尽时，即使指定资源已全部取得，快照仍可能标为部分完成。

离线回放不读取现场 inventory，也不连接 BMC，
它会区分实采的 HTTP 404、采集失败和未采路径。IPMI、NVOS 和写操作仍需实机验证。

导出会遮盖常见凭据字段、序列号和地址，保留适配所需的资源 ID 和 OEM 结构。
分享文件前请检查厂商自定义字段和资源 ID 是否含现场信息。
## Bash 补全与常用短命令

执行一次 `./nodetools completion install`，再在当前 Bash 中加载：

```bash
source ~/.local/share/nodetools/completion.bash
```

后续登录的 Bash 会通过 `~/.profile` 加载。Tab 可补全子命令、动作、选项、
库存节点与分组、文件路径；补全过程不访问设备。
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
Dell PowerEdge XE9780 支持批量操作，例如 `./nodebmc "$NODELIST" ipmi --set enable --jobs 100`。省略 `--jobs` 时使用清单 jobs，未配置时默认 18。单机可用 `./nodebmc HOST ipmi --set enable` 或
`./nodebmc HOST ipmi --set disable`。开启前确认管理网络访问范围。
仅修改协议开关，保留权限上限，不重启。关闭后 IPMI 命令将无法连接。
开启后会查询电源状态，若验证失败，先回读开关，变更可能已经生效。
单节点默认 `nodepower` 查询失败后会尝试通过 Redfish 判断协议是否关闭。

## Dell PowerEdge XE9780

`nodemon node01 --gpu-details --json` 可在 iDRAC 提供 HGX 传感器时读取每张卡的 GPU 温度、HBM 温度和功耗。默认汇总保持原 CSV 格式，缺少 GPU 功耗时显示 `NA`。

`nodefan node01 max` 和 `nodefan node01 auto` 只调整 FanSpeedOffset，保留 ThermalProfile。成功表示配置已回读确认，转速可能仍在变化。可用 `nodefan node01` 核对实际转速。风扇控制默认单节点预算为 180 秒，可用 `--node-timeout` 覆盖。

旧清单的 dell 标签归入 compute，保留 DELL 分组。管理端执行 `nodetools_runtime/oem/vendors/dell/hgx/ins-racadm.sh --check` 检查依赖。用 `nodebios node01 bf3-status` 查看网卡配置，用 `nodepsu node01 policy` 查询策略，用 `nodepsu node01 policy --help` 查看该节点可用的模式。`nodemon node01 --psu-policy` 追加策略和运行状态。
指定模式立即写入单台节点。例如 `nodepsu node01 policy nm` 开启模块冗余。`nodepsu node01 policy max --dry-run` 仅预览，去掉 `--dry-run` 会关闭冗余。详见[旧脚本对照](DELL-XE9780.md)。

Aivres/KAYTUS 的 nodevm status 在 OEM 服务不可用而标准槽位仍可读时显示槽位，并明确提示服务不可用；未报告的插入状态显示 NA。挂载操作须另行完成服务与槽位就绪检查。

### 虚拟介质网络诊断

`nodevm NODE diagnose URL` 只读检查 HTTP/HTTPS 介质服务及服务器回程路径。
`--capture SECONDS` 有限时观察连接头，不执行挂载。已有抓包可用 `--client-ip IP --ingress IFACE`。
发现异常会输出临时路由、验证及撤销建议，不自动执行。
用法、边界和 SMC 已验证案例见[介质网络排障](VIRTUAL-MEDIA-NETWORK.md)。

### nodeinventory NODE --gpu-identity

按固件返回顺序显示 GPU ID、序列号、UUID 和部件号，缺失值显示为 -。原 --gpu 输出保持不变。

### DGX B300 nodevm

DGX B300（BMC 01.01.44）支持只读 NFS ISO。示例 IP 须替换为 BMC 能访问的服务器。先记录服务状态。mount 或 insert 自动启用远程介质并选空 CD。仅挂载一张镜像时直接 eject，多张时指定完整 URL。仅在原先禁用且全部槽位已空时执行 stop，恢复禁用。stop 作用于整个远程介质服务。挂载或弹出默认节点预算 60 秒，显式超时优先。失败时先查 status 和 BMC 任务，再决定是否清理或重试。

```bash
image=nfs://192.0.2.5/iso/probe.iso
./nodevm dgx-02 status
./nodevm dgx-02 mount "$image"
./nodevm dgx-02 status
./nodevm dgx-02 eject
./nodevm dgx-02 status
./nodevm dgx-02 stop
```

## 在任意目录运行命令

将下面第一行加入 `~/.profile`，重新登录后即可直接运行 `nodelist`。请按实际安装位置修改路径。

```bash
export PATH="/home/cmsupport/workspace/nodetools:$PATH"
nodelist
```

读取清单时依次优先使用命令指定的文件、环境变量 `NODETOOLS_INVENTORY`、nodetools 根目录的 `inventory.ini`。指定的文件缺失时会报错。若希望固定指定清单，可在 `~/.profile` 中加入以下一行。

```bash
export NODETOOLS_INVENTORY=/home/cmsupport/workspace/nodetools/inventory.ini
```

`inventory import` 省略输出路径时仍写入当前目录。
