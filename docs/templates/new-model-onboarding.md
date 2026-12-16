# 新机型接入核查模板

规范：[BMC 机型适配标准 v1.6](../BMC-ADAPTATION-STANDARD.md)。默认核查只读，电源默认仅查状态；控制操作按已有授权和测试窗口执行。

复制本模板后填写；本文件不记录具体设备结果。
要求见[检查表](../NEW-MODEL-CHECKLIST.md)；
[English template](new-model-onboarding.en.md)。

## 1. 接入范围

| 字段 | 待填写内容 |
| --- | --- |
| 适用标准版本 / 条目 / 例外依据 | |
| 产品归属厂商 / 实际组件厂商 / BMC 协议体系 | |
| 产品类别 / NVL 型号 / 组成角色 / 组件具体型号 | |
| OEM / 实报型号 / 角色 / 平台 / 代际 | |
| CPU / 插槽与核数 / 内存 / NIC / 存储 / 散热拓扑 | |
| BMC / BIOS / NIC 等固件与布局 | |
| 适配器 / 代码提交 / 日期 / 负责人 | |
| 验证范围：只读、写入、交互、模拟批量、物理批量 | |
| 节点数量 / 选择器 / 并发 / 超时预算 | |
| 受限原始证据位置（不填凭据） | |
| 匹配脱敏样本 / 清单 / 校验和 / 回放 | |

实现：未实现、部分实现、已实现；自动回归：未运行、通过、失败。
实机状态：已验证、失败、未验证、不支持、不适用。
未填项视为未验证；失败项必须记录现象与缺口。
不支持须有该机型接口或厂商证据；不适用须说明拓扑/角色依据。

## 2. 能力矩阵

每个动作、后端、协议及布局分别增行。自动测试不能代替实机结果。

| 条目 / 能力 / 动作 / 后端 / 协议 | 实现 | 自动回归 | 只读实机 | 控制/交互实机 | 物理批量 | 命令/证据/缺口 |
| --- | --- | --- | --- | --- | --- | --- |
| 身份识别、拓扑与适配器选择 | | | | | | |
| 认证、传输、断连、预算、连接释放 | | | | | | |
| 风扇读取与完整性 | | | | | | |
| PSU / HSC 读取及输入输出来源 | | | | | | |
| 风扇控制 max / auto / 恢复 | | | | | | |
| 温度 / Absent / 进风口 / 监控 | | | | | | |
| RemoteMedia 槽位与状态 | | | | | | |
| RemoteMedia 挂载 / 回读 / 弹出 / 回读（各协议） | | | | | | |
| BIOS 当前 / pending / registry / base | | | | | | |
| BIOS opt / SPEC CPU 来源与差异 | | | | | | |
| BIOS 预览 / 暂存 / 生效 / 恢复 | | | | | | |
| 主机物理网卡 MAC / 端口映射 / 完整性 | | | | | | |
| 当前与 pending 启动顺序 / 一次性覆盖 | | | | | | |
| 启动顺序设置预览 / 提交 / 生效 / 恢复 | | | | | | |
| CAP-POWER 电源状态（默认只读） | | | | | | |
| CAP-POWER 开机 / 关机（授权后实测） | | | | | | |
| CAP-BOOT 一次性启动 / 网络启动 | | | | | | |
| inventory / FRU / 固件查询与升级 | | | | | | |
| 日志 / BMC 账号 / task | | | | | | |
| nodeconsole（计算节点必验）/ 后端 / 主机输出 / 退出 / 清理 | | | | | | |
| OS 操作 | | | | | | |
| 固定端点 / 回退 / 显式资源选择 | | | | | | |
| 批量、故障隔离、增量结果与资源使用 | | | | | | |
| CLI help / debug / 示例 / 回归 / 交付 | | | | | | |

实现、自动回归与各类实机结果独立填写，不能互相代替。电源状态通过不代表开机/关机实测通过。

## 3. 单项核查记录（每个矩阵行复制一次）

[TEST-01](../BMC-ADAPTATION-STANDARD.md#TEST-01)
- 注入的响应或故障，每个逻辑动作实际发送的方法、目标和写入次数
- 逐节点输出、进程退出码、任务状态和独立回读的预期与实际结果
- 示例解析与选路、证据缺口、删除或保留的冗余及理由

- 能力、动作、后端、协议、适用固件/布局：
- 执行前提与写入/重启授权范围：
- 基线、目标资源、预期读数/单位/健康状态：
- 精确命令、选择器、并发、超时：
- 预期请求路径/顺序/数量：
- 实际请求、重试、读数、退出码、耗时：
- 错误/超时/缺项、零值、告警、分页与回退结果：
- 自动测试、实机只读、实机写入、物理批量证据（分别记录）：
- 恢复步骤、最终配置与实际状态回读：
- 状态、缺口、下一步：

仅 HTTP 2xx、配置已接受或已暂存不能证明操作成功或已经生效。

## 4. 重点能力补充字段

### 风扇与 PSU

- 实际物理数量、位置、ID、单位；输入/输出功率来源：
- 冷却模式/最低转速/固定 PWM 或 RPM 的语义与官方依据：
- max 前后相同风扇的读数、健康及稳定条件：
- auto 与约定原状态的区别、最终恢复回读：
- 不可用、零值、缺读数、告警和批量覆盖：

### RemoteMedia（每个协议复制一次）

- 协议、厂商接口依据、槽位、介质类型：
- 起始状态与占用保护；测试镜像来源（不含凭据）：
- 挂载动作与镜像身份回读：
- 弹出动作与最终空槽回读：
- 其他槽位、启动覆盖和电源状态未被意外改变的证据：
- 临时镜像服务关闭、凭据清理、失败后的状态核实：

### BIOS 与 SPEC CPU

- 正式结果 URL / 结果 ID / 查询日期 / 负载类别：
- 测试平台、CPU/插槽、内存、BIOS、散热与目标机器的差异：
- 厂商参数说明、属性注册表、支持值与依赖：
- 项目 NUMA/虚拟化策略覆盖及原因：
- 缺少匹配提交时的检索范围与替代参考；保持未验证：
- 目标负载实测、激活后 OS 拓扑证据；无实测不称“最优”：

| 属性 | 当前 | base / opt / manual 目标 | 支持值/来源 | 策略差异 | 暂存回读 | 生效回读 |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | |

### MAC 地址查询

| NIC / 物理端口 | 主机 MAC（公开证据须脱敏） | 速率/端口映射 | 资源来源 | 与启动项对应 | 预期/实际数量 |
| --- | --- | --- | --- | --- | --- |
| | | | | | |

- OEM 实现和厂商字段格式；可用型号、槽位、PCI/BDF：
- 实际 NIC/端口与默认 CLI 的逐行、逐字段、顺序对照及原始证据：
- Down、零值、空字段、多地址及完整分页回归；预期与实际端口、缺失和未验证项：
- BMC 管理口、主机物理口与启动项 MAC 的区分依据：

- MAC 资料验收：逐端口证据表、BF3 实际卡数及每卡端口、MAC/PCI/型号关联、完整 BootOptions/UEFI 路径、默认 BMC 成员详情、脱敏后默认 CLI 与 nodebootorder 对照；具体缺项见机型清单。

### 启动顺序及设置

- 当前 UEFI/Legacy、持久顺序、一次性覆盖、pending：
- BootOptions 与磁盘、NIC/MAC、虚拟介质的完整映射：
- 目标、预览差异、保留未选项、幂等性与允许值校验：
- 设置提交、pending 回读；是否需重启及独立授权：
- 生效验证、实际启动结果和约定恢复状态：

## 5. 验收与遗留项

- [ ] 必查矩阵逐项记录状态，不以不支持/不适用掩盖失败。
- [ ] 风扇与 PSU 成对验证，读数和所需批量覆盖完整。
- [ ] 自动、实机只读、写入/交互、物理批量结果分别说明。
- [ ] 脱敏样本、清单、校验和、严格回放与支持目录一致。
- [ ] 固定路径/回退、故障隔离、资源释放和 help/debug 回归通过。
- [ ] 完整 pytest 与 git diff --check 通过，附命令和结果位置。
- [ ] 写入后的配置与实际状态、介质/临时服务/凭据均已核实清理。
- [ ] 未激活配置、未验证能力和物理规模缺口明确保留。
- [ ] 按能力给出结论，未满足整机门槛不宣称整机通过。

| 未完成/失败项 | 影响范围 | 证据 | 下一步/负责人 | 阻塞何种验收 |
| --- | --- | --- | --- | --- |
| | | | | |

- [ ] RemoteMedia 开关路径/原值：____；已开启免写：____；关闭→开启→回读：____；未知/失败阻断：____；恢复：____。
- [ ] 独立机型类/注册：____；公共协议基类：____；独立能力与证据：____。

## 标准条目对应

按本次范围逐项关联以下条目；未覆盖项标明缺口，不能留作隐含通过。

[MODEL-01](../BMC-ADAPTATION-STANDARD.md#MODEL-01) · [ARCH-01](../BMC-ADAPTATION-STANDARD.md#ARCH-01) · [ROUTE-01](../BMC-ADAPTATION-STANDARD.md#ROUTE-01) · [CATALOG-01](../BMC-ADAPTATION-STANDARD.md#CATALOG-01) · [CAP-MAC](../BMC-ADAPTATION-STANDARD.md#CAP-MAC) · [CAP-FAN](../BMC-ADAPTATION-STANDARD.md#CAP-FAN) · [CAP-PSU](../BMC-ADAPTATION-STANDARD.md#CAP-PSU) · [CAP-POWER](../BMC-ADAPTATION-STANDARD.md#CAP-POWER) · [CAP-BIOS](../BMC-ADAPTATION-STANDARD.md#CAP-BIOS) · [CAP-CONSOLE](../BMC-ADAPTATION-STANDARD.md#CAP-CONSOLE) · [CAP-LOG](../BMC-ADAPTATION-STANDARD.md#CAP-LOG) · [CAP-BOOT](../BMC-ADAPTATION-STANDARD.md#CAP-BOOT) · [CAP-VM](../BMC-ADAPTATION-STANDARD.md#CAP-VM) · [READ-01](../BMC-ADAPTATION-STANDARD.md#READ-01) · [WRITE-01](../BMC-ADAPTATION-STANDARD.md#WRITE-01) · [WRITE-02](../BMC-ADAPTATION-STANDARD.md#WRITE-02) · [WRITE-03](../BMC-ADAPTATION-STANDARD.md#WRITE-03) · [TRANSPORT-01](../BMC-ADAPTATION-STANDARD.md#TRANSPORT-01) · [BULK-01](../BMC-ADAPTATION-STANDARD.md#BULK-01) · [CLI-01](../BMC-ADAPTATION-STANDARD.md#CLI-01) · [EVIDENCE-01](../BMC-ADAPTATION-STANDARD.md#EVIDENCE-01) · [MAINT-01](../BMC-ADAPTATION-STANDARD.md#MAINT-01) · [GOVERN-01](../BMC-ADAPTATION-STANDARD.md#GOVERN-01)
