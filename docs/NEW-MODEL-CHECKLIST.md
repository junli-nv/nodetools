# 新机型接入与已有机型复核检查表

规范来源：[BMC 机型接入与适配标准 v1.7](BMC-ADAPTATION-STANDARD.md)；
[English checklist](NEW-MODEL-CHECKLIST.en.md)。
适用于新型号、已有实现整理和固件复核。规范正文定义门槛，本表负责执行对应。
按任务需要使用[空白模板](templates/new-model-onboarding.md)，不自动创建实机报告。

## 执行阶段

1. 核对型号、角色、固件、样本和适用范围；整理实现/自动回归状态与缺口。
2. 默认只读核查：MAC、风扇、PSU/HSC、电源状态、可用 BIOS/日志/启动/介质查询。
   真正无写入的预览可纳入；默认不做开关机、风扇设置、BIOS/启动修改、
   介质挂载、日志清除、重置或升级。
3. 按已有任务授权开展控制/交互验证；未覆盖的操作另定范围，已有授权不重复确认。
   缺授权/窗口保持未实测，不为验收中断生产。
4. 分别汇总结构合规、基础功能、增强项、自动/实机/物理批量证据与恢复。
   只读通过不等于控制通过；缺成对/所需批量证据不宣称整机完成。

- [ ] 有 [Shell 原型](DEVELOPMENT.md#shell-prototype)时，确认预期输出，记录同源比对差异和回归结果。

## 条目对应

| 标准条目 | 核查动作 |
| --- | --- |
| [MODEL-01](BMC-ADAPTATION-STANDARD.md#MODEL-01) | 核对实报型号/别名、固件、角色、拓扑和控制器；配置差异不拆机型。 |
| [ARCH-01](BMC-ADAPTATION-STANDARD.md#ARCH-01) | 独立机型入口、共用厂商流程及明确能力；不从另一具体机型继承。 |
| [ROUTE-01](BMC-ADAPTATION-STANDARD.md#ROUTE-01) | 核对读写入口一致、显式资源、缓存冲突和能力范围内回退。 |
| [CATALOG-01](BMC-ADAPTATION-STANDARD.md#CATALOG-01) | 分别核对必须/基础应具备/增强项及其他已有能力，标出全部缺口。 |
| [CAP-MAC](BMC-ADAPTATION-STANDARD.md#CAP-MAC) | 厂商 OEM 实现字段和格式；逐项核对实际 NIC/端口 MAC、定位字段、管理来源、顺序及分页。真实 CLI 比对原始响应或旧输出，覆盖 Down、零值和空字段，记录证据与缺项。 逐端口证据及采集字段按 [MAC 快照采集与验收](DEVELOPMENT.md#mac-快照采集与验收) 检查。 |
| [CAP-FAN](BMC-ADAPTATION-STANDARD.md#CAP-FAN) | 默认只读转速/健康/配置；授权后才做 max/auto、稳定回读及约定恢复。 核对 机型固定单位、RPM 缺失时不切换到 PWM及 `--details` 全部通道。 |
| [CAP-PSU](BMC-ADAPTATION-STANDARD.md#CAP-PSU) | 与 fan 成对检查物理 PSU 或明确 HSC 代理；未知不当健康。 |
| [CAP-POWER](BMC-ADAPTATION-STANDARD.md#CAP-POWER) | 默认仅查状态；开机/关机实现、自动回归及实际操作证据分开。 |
| [CAP-BIOS](BMC-ADAPTATION-STANDARD.md#CAP-BIOS) | 默认查当前/pending/registry 和无写预览；设置与激活按授权验证，保留 SPEC CPU 来源。 |
| [CAP-CONSOLE](BMC-ADAPTATION-STANDARD.md#CAP-CONSOLE) | `nodeconsole` 计算节点必验。记录后端、认证、实际进入串口、主机输出、本地退出及清理结果。仅有 BMC 提示符不能通过。 |
| [CAP-LOG](BMC-ADAPTATION-STANDARD.md#CAP-LOG) | 查询来源、完整分页、时间/严重性及有效空日志；清除另列。 |
| [CAP-BOOT](BMC-ADAPTATION-STANDARD.md#CAP-BOOT) | 默认查持久/pending/一次性启动；修改、重启生效与恢复分别授权验证。 |
| [CAP-VM](BMC-ADAPTATION-STANDARD.md#CAP-VM) | 默认查服务/槽位；授权挂载先确认已生效、保护占用，逐协议验证与清理。 |
| [READ-01](BMC-ADAPTATION-STANDARD.md#READ-01) | 生产 Runner/CLI 核对精确路径/数量、动态配置、单位、零值/缺项/分页与回退。 |
| [WRITE-01](BMC-ADAPTATION-STANDARD.md#WRITE-01) | 界定只读范围和已有授权；无权操作保持未实测，不重复请求已有授权。 |
| [WRITE-02](BMC-ADAPTATION-STANDARD.md#WRITE-02) | 自动回归前置检查、幂等、冲突、部分成功及恢复；实机操作依授权执行。 |
| [TEST-01](BMC-ADAPTATION-STANDARD.md#TEST-01) | 从 CLI 到 HTTP 客户端核对实际写请求，检查失败路径、退出码、示例、覆盖缺口和代码冗余。 |
| [WRITE-03](BMC-ADAPTATION-STANDARD.md#WRITE-03) | 覆盖异步/旧缓存/丢响应/暂存与生效；不盲目重写，不越过总预算。 |
| [TRANSPORT-01](BMC-ADAPTATION-STANDARD.md#TRANSPORT-01) | 分别记录后端和凭据路由，分类权限/许可证/配置/故障并核对连接关闭与脱敏。 |
| [BULK-01](BMC-ADAPTATION-STANDARD.md#BULK-01) | 按要求选择器/并发检查成对 fan/PSU、故障隔离、队列预算、增量保存及实际规模。 |
| [CLI-01](BMC-ADAPTATION-STANDARD.md#CLI-01) | 核对语法、默认只读、退出码、help/debug/结构化输出与兼容性。 |
| [EVIDENCE-01](BMC-ADAPTATION-STANDARD.md#EVIDENCE-01) | 实现/自动/只读实机/控制交互/物理批量独立记录；匹配样本、索引、校验和及严格回放。 |
| [MAINT-01](BMC-ADAPTATION-STANDARD.md#MAINT-01) | 评估固件兼容、公共变更的跨机型回归、退化及历史证据缺口。 |
| [GOVERN-01](BMC-ADAPTATION-STANDARD.md#GOVERN-01) | 记录标准版本、例外依据和整改项；同步双语、完整 pytest、diff 检查及交付范围。 |
| [LAYER-01](BMC-ADAPTATION-STANDARD.md#LAYER-01) | 核对通用/厂商边界及产品内独立 powershelf 实现。 |
| [DATA-01](BMC-ADAPTATION-STANDARD.md#DATA-01) | 核对厂商/机型索引、原始响应哈希、校验和及严格回放。 |
| [INVENTORY-01](BMC-ADAPTATION-STANDARD.md#INVENTORY-01) | 解析唯一示例，检查厂商/角色选路，同次更新相关文档。 实机核查从项目根目录省略 `-i`，验证[默认加载 inventory.ini](DEVELOPMENT.md#live-inventory)，使用其他库存时注明原因。 |

## 记录与结论

按能力/动作/后端/协议/固件布局增行，分别记录：
实现状态、自动回归、只读实机、控制/交互实机、物理批量、命令/预期/实际、
精确请求/读数/耗时、证据、恢复、缺口及下一步。

实机状态：已验证、失败、未验证、不支持、不适用。空白视为未验证；
失败保留证据，不支持/不适用有依据，权限/许可证/配置不足不直接归为不支持。
电源允许记录“状态已实测；开机/关机已实现且自动回归通过；控制实机未测”。
同型号和匹配固件/布局的证据可引用范围，不要求每台重复开关机。

公开样本须脱敏，受限原始记录与提交版本可追溯。温度、功耗、账号、固件升级、
任务、SOL 等其他已实现能力也逐项列出。本表不授予写入或传输权限，
也不因规范更新而把历史缺口改为通过。

迁移执行：[整改计划](BMC-ADAPTATION-PLAN.md)。逐厂商、NVL 型号和三个角色核对覆盖、实际组件厂商、兼容与样本。

同次核对 LAYER-01 通用/厂商边界、DATA-01 资料索引与校验和、INVENTORY-01 示例解析和命令角色。

- [ ] [ARCH-01](BMC-ADAPTATION-STANDARD.md#ARCH-01)：列出同平台注册机型及模块，统一拆分、注册与认证引用；运行 test_model_module_layout.py 和全套回归。

### nodeinventory --gpu-identity

GPU 身份回放需保存 Systems 下的 Processors 集合及 GPU 成员的 Id、SerialNumber、UUID、PartNumber。UUID 缺失时，保存 Links.PCIeDevice 指向的资源。对照节点实际 GPU 数量逐卡核对，并区分设备缺少字段与快照缺少响应。

## 批量日志分析

新增机型或改变输出时，核对旧脚本及注释中的过滤规则。按厂商、角色和实际字段更新中英文 Shell 示例，用脱敏日志或快照验证缺项、全批异常、正常波动和采集失败。记录阈值适用范围。bak 只做通用比较。

[批量日志分析](LOG-ANALYSIS.md)
