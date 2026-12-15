# nodetools 架构整改计划

基线为 1e3c0ce。本页跟踪迁移，第一阶段已建立静态对照和离线基线。运行行为以已发布的代码和示例为准。
[开发指南](DEVELOPMENT.md) · [English guide](DEVELOPMENT.en.md) · [BMC 适配计划](BMC-ADAPTATION-PLAN.md) · [适配标准](BMC-ADAPTATION-STANDARD.md)

## 为什么调整

旧 Shell 工具按厂商查找功能。当前选择逻辑分散在公共分派、代际、型号和能力分支中，HGX 精确适配还依赖 B300。
旧清单首列混用厂商和设备角色，未知标签可能落入 switch。现场 1008 条 Dell 记录的基本信息只有厂商、主机名、BMC 地址。
保留统一命令、并发、超时、凭据处理和离线回放，让日常配置和定位厂商实现都更直接。

## 目标布局

以下是 nodetools_runtime/oem/vendors/ 下的示意路径。文件按实际差异创建。

    hpe/generic/
    dell/hgx/
      bios.py  boot.py  fan.py  power.py  racadm.py
      models/xe9780.py
    smc/nvl/
      gb200/compute_tray.py  gb200/nvswitch_tray.py  gb200/powershelf.py
      gb300/compute_tray.py  gb300/nvswitch_tray.py  gb300/powershelf.py

HGX 从厂商通用实现开始，仅覆盖型号差异。NVL 先选整机厂商和机型，再选角色。
例如只调整 SMC GB300 的 PowerShelf 时，验证 GB200 和另外两个角色仍沿用原行为。
允许局部重复，避免为消除重复引入跨代继承。PowerShelf 按整机厂商、机型和角色直接使用已认证的配套实现。正常查询不额外探测供应商。认证记录包含组件供应商、型号、固件和接口。若实测出现不同配套，在对应机型内部处理。证据不全或身份冲突时禁止专用控制。

## HGX 通用操作与性能验收

给定 `oem=dell` 和 `platform=hgx`，直接选择 Dell HGX 实现。同组允许不同型号。配置 `gpu=b300` 可直接匹配 XE9780。仅在确有差异时采用型号覆盖，显式禁用的动作不得退回通用实现。

- 不新增硬件身份缓存、批量 discover 命令或预热步骤。已有缓存与 `--no-cache` 保持原有语义。正常路径在空缓存下也能工作。
- 读取优先使用已验证的厂商端点。只有请求所需的资源缺失或校验失败时才在该能力范围内发现资源。尊重用户显式选择的资源 ID。
- BIOS 通用预设优先复用本次读取的 Attributes。核对厂商语义、目标允许值、可写性和依赖条件，跳过已符合项。以 Dell 的 SysProfile、SubNumaCluster 和 ProcVirtualization 为例，迁移前逐项核实适用范围，属性同名不足以证明兼容。
- 仅在具体操作需要时补查必要信息。保留现有机型、处理器、固件和目标身份保护，已有专用预设未经验证不得放宽。无法确认适用性时停止写入并说明原因。
- 用模拟传输从 runtime.Runner 验证单节点和多节点的实际请求序列。空缓存且仅配置厂商、平台和基本连接信息时，通用查询每台额外身份探测为零。分别测试型号差异、预设无变化、目标值不可用和身份冲突，后三种情况不得产生写请求。

## 七阶段清单

每项完成后记录提交号、测试结果与未覆盖范围。有实机证据时链接对应记录。每阶段独立提交，保留可回退边界。

- [x] 1. 新旧功能对照。见[逐项对照](OEM-CROSSWALK.md)和[整改前基线](REFACTOR-BASELINE.md)。逐项核对旧 tools/hc/nodetools 顶层入口、oem/ 下脚本、公共函数和新版实际调用链，包含依赖安装。每个动作分别标记等价、差异、缺失、明确不支持或待验证。先核对样本，再核对实现。
- [x] 2. Inventory。实现下方导入与示例计划。解析完整示例及裁剪后的单厂商配置，检查分组选择、凭据继承、角色和最终适配器。重复导入应无变化。
- [x] 3. 分派。验证空缓存下的厂商直达路径和必要的安全检查。覆盖 HGX 无代际、精确型号、显式禁用、NVL 两代三角色和未知设备。核对正常读取的请求路径、次数与回退。
- [x] 4. Generic 与 HGX。按第一阶段清单逐厂商整理，包括 Dell RACADM。验证型号覆盖、同厂其他型号和其他厂商，确认 Dell NVL 无 RACADM 依赖。
- [x] 5. NVL。逐整机厂商和机型核对三角色，标明未支持项。测试不同组件供应商、身份冲突和跨代隔离。验证迁移后的实际目标，旧字段必须报错。
- [x] 6. 公共代码。逐项迁出 GBXX 默认业务和厂商特判，删除已无调用的注册和回退。对比迁移前后的命令、输出、错误和请求。未支持的控制动作零写入。
- [x] 7. 验收。运行全套测试、样本回放和示例检查，更新双语文档与[支持目录](SUPPORTED_PLATFORMS.md)。按[检查表](NEW-MODEL-CHECKLIST.md)逐机型核验，包含 nodeconsole。实机缺口单列，不能用离线通过代替。

## 第一阶段结果

基线提交 9a74960。198 个文件入表，包含同名副本、辅助入口和参考资料。1772 项测试通过。两份归档缺失，三项 MAC 回放待补。完成标记仅覆盖对照工作。后续各阶段按控制风险、证据和实际需求复核差异，不自动恢复危险或未经验证的旧行为。

## 第二阶段结果

基于 bf5bced。离线测试 1782 项通过，单一示例和裁剪后的 Dell 组均可解析。现场 1008 台 Dell HGX 在内存中导入，逐台核对地址一致，重复导入无变化。现场文件未迁移，未执行硬件操作。Wistron GB300 使用已确认的组件映射，SMC 和 Lenovo 的未确认组合保留只读发现。

## 第三阶段结果

基于 da8e07a。1794 项离线测试通过。Dell HGX 只配置厂商和平台时，XE9780 1.30.60.52 快照单机和双机回放每台 BIOS 2 GET、MAC 1 GET，均无身份探测。BIOS 注册表不匹配时回退 RACADM。仅精确 XE9780 额外检查物理端口布局。其他型号、固件及实机时延未验证，其他能力继续按原有要求获取身份。型号注册不再硬编码 B300。验证显式禁用、未知设备、Wistron GB200 与 GB300 三角色分派。整机与组件的逐厂商验证留在第五阶段。

## 第四阶段结果

基于 3d0caa7，1817 项离线测试通过。旧实现的逐动作差异仍见 [OEM 对照表](OEM-CROSSWALK.md)，其中路径为基线版本。此阶段核验目录、分派和权限边界，未做实机操作。

- Dell HGX 的 BIOS、作业、诊断、电源策略和 RACADM 位于 dell/hgx，XE9780 覆盖位于 hgx/models。RACADM 按需加载，独立进程验证 Dell GB200、GB300 三角色均不加载该模块。管理节点安装入口仍为 scripts/ins-racadm.sh。
- HPE 账户删除归 generic，Aivres 网络启动归 hgx，KAYTUS 监控归 hgx。SMC 网络启动与监控在同厂 HGX 和 NVL 共用。KAYTUS 仅按已登记型号选择专用监控，未登记型号不借用 KR9288 实现。
- tests/test_vendor_layout.py 覆盖 Dell、HPE、Aivres、AMI、BYD、Cisco、Compal、DGX、Gigabyte、Lenovo、Netweb、SMC 的默认与未列型号，另测六种精确组合。tests/test_tray_monitor.py 核对厂商、平台、角色隔离。测试不证明旧脚本全部等价，Dell BF3 模式写入、DGX 固件升级和 Lenovo OneCLI reseat 仍未补齐。未恢复旧脚本隐式重启。

## 第五阶段结果

基于 dcdf4e1，1894 项离线测试通过。见 [NVL 分派表](NVL-VALIDATION.md) 和 tests/test_nvl_product_roles.py。核对 10 家厂商、两代、三角色共 60 条默认路径。验证新版清单、组件选择、跨代隔离和身份冲突，按样本分别回放 NVOS 与 Redfish。SMC 和 Lenovo 未恢复的配套明细保留历史状态，不新增固定绑定。未操作实机。

## 第六阶段结果

基于 a8fe9de，1903 项离线测试通过。38 组模拟对照覆盖电源、日志、BIOS、MAC、虚拟介质，所选适配器的输出、异常、Redfish 请求及 IPMI 参数一致。未操作实机。

GB 托盘行为移至 NVIDIA NVL，基础设施固定写路径限定在 NVIDIA 参考适配器。AMI 虚拟介质按适配器选择，Lenovo GB300 保留空集合状态说明。Delta 状态、SMC GPU 端点和 KAYTUS 风扇回退归属相应厂商。删除重复型号分支和单项 NVOS 映射。未知设备不再继承 GB 特定操作。未支持动作的零写入检查见 tests/test_oem_write_guards.py。

## 第七阶段结果

离线核对 40 项校验和、两套示例和 1008 台主机的重复导入。现场 inventory 未切换。[逐机型证据与未通过项](SUPPORTED_PLATFORMS.md#refactor-acceptance)单列，未新增实机认证。

## Inventory 迁移目标

主机行只需名称和 `host=` 地址。参数优先级为单机、分组、全局。分组和主机名用于组织与选择，不能要求名称中包含厂商、角色或代际。无需重复列出角色清单，保留业务组和 POD 选择。

    [all:vars]
    bmc_username=root
    bmc_password=CHANGE_ME
    ipmi_bmc_username=root
    ipmi_bmc_password=CHANGE_ME

即使两套凭据相同也显式提供四项。统一解析、生成、导入、认证调用、帮助和测试，不保留 `bmc_user` 别名。切换前检查旧键并提示人工改名，禁止静默忽略或自动改写现场配置。
### 导入规则

以下为迁移后的命令格式。每批必须提供 --oem 和 --platform，混合环境分批导入。

    ./nodetools inventory import hosts.list passwd.sh --oem dell --platform hgx --gpu b300
    ./nodetools inventory import hosts.list passwd.sh --oem hpe --platform generic
    ./nodetools inventory import hosts.list passwd.sh --oem smc --platform nvl --gpu gb300

- hosts.list 仅接受三列，依次为设备标签、主机名、BMC 地址。已知厂商标签对应 compute，须与指定 OEM 一致。PhysicalNode、Switch、PowerShelf 分别映射 compute、nvswitch、powershelf。
- 缺少必填参数、标签未知、厂商冲突、角色与平台不匹配或列数错误时明确报错。不从主机名猜测，不访问 BMC。
- 只解析 passwd.sh 的四个认证赋值，原样导入，不执行脚本。保留人工设置，报告已有地址或配置冲突。测试重复导入无变化，错误信息不输出密码。

### 单一示例

只维护 [inventory.example.ini](../inventory.example.ini)。三类分组同时生效，单厂商环境直接裁剪。使用文档地址和占位密码，高级资源覆盖放入 README。区分样本、历史验证和逐能力认证。

| 平台 | 示例范围 | 选择规则 |
| --- | --- | --- |
| `generic` | HPE DL380 Gen11、DL325 Gen10 Plus | 默认 compute，按厂商实现，型号按需覆盖 |
| `hgx` | Dell XE9780、SMC SYS-822GS-NBRT 和 NB3RT、Aivres 与 KAYTUS KR9288-X3 | 默认 compute，同厂不同型号可同组 |
| `nvl` | 已有三角色历史记录的 SMC、Wistron、Lenovo GB300 | 每家分别指定 compute、nvswitch、powershelf。GB200 单独测试，不借用 GB300 认证 |

NVL 示例按 `smc_nvl_compute`、`smc_nvl_nvswitch`、`smc_nvl_powershelf` 命名。简写由 `oem` 表示整机，`platform` 指定机型，`role` 指定角色。示例须在每组或其继承范围内明确填写整机厂商和平台。
每台设备必须有生效的 `oem` 和 `platform`，允许从全局或分组继承。平台取 `generic`、`hgx`、`nvl`。NVL 须明确 `role`。

建议填写可选字段 `gpu`，例如 `b300`、`l20`、`rtx` 或自定义名称。`platform` 单独决定架构。按 `oem + platform + gpu` 匹配登记的实现，未匹配时走该架构的通用路径。Dell XE9780 使用 `oem=dell`、`platform=hgx`、`gpu=b300`。导入时可传 `--gpu b300`。不要在清单中填写 `system_model`、`generation` 或 `product_vendor`。

**HGX 机型差异处理。** `oem` 和 `platform` 对应 `oem/vendors/<oem>/hgx/`。同厂商、同架构的机型优先复用该目录下的 BMC 实现，`models/` 只维护已确认的机型差异。即使同一 GPU 对应多个整机型号，只要 BMC 行为一致，就继续共用实现和 inventory 配置。

当前 inventory 不接受 `model`。只有实测确认同一 `oem + platform + gpu` 下的机型需要不同处理时，才考虑新增可选的 `model`。届时可用 `model=xe9780` 对应 `dell/hgx/models/xe9780.py`。按能力优先选择机型覆盖，其次是 GPU 对应的已认证实现、厂商 HGX 通用实现、标准协议实现。保留写操作的实机身份校验。
移除 inventory 的 `generation` 和 `product_vendor`，不保留兼容分支。旧 `platform=nvl` 须改为实际机型，原整机厂商填入 `oem`。内部认证记录仍保留代际与组件信息。测试缺失字段、旧键拒绝和各厂商的目标选择。
