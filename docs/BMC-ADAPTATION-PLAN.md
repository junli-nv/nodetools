# BMC 适配整改与组织迁移计划

依据：[适配标准 v1.7](BMC-ADAPTATION-STANDARD.md)；
[English](BMC-ADAPTATION-PLAN.en.md)。本文件记录工作顺序和退出条件，
不代替逐机型证据，也不宣称缺少实测的能力通过。

## 目标结构

```text
vendors/<vendor>/
├── generic/                 # 普通服务器具体型号及共用 BMC 实现
├── hgx/                    # HGX 具体型号及共用 BMC 实现
└── nvl/
    ├── common.py           # 厂商共用流程与旧代际回退
    ├── gb200/
    │   ├── compute_tray
    │   ├── nvswitch_tray
    │   └── powershelf
    └── gb300/
        ├── compute_tray
        ├── nvswitch_tray
        └── powershelf
```

三个角色在注册中都要明确交代；仅为已实现角色建立可执行入口，
空槽表示未登记实现/待核实，不代表产品必然存在或硬件不支持。
产品归属和实际组件厂商分别记录。powershelf 完整实现由整机厂商/型号独立维护，
无证据时不建立整套 NVL 产品绑定。每个角色使用自身身份和正确后端。
公共协议不归到虚构的整机厂商，例如 AMI 接口不等于产品厂商为 AMI。

## 已确认的组织约束

按[标准正文](BMC-ADAPTATION-STANDARD.md)的 ARCH-01 及 LAYER-01/DATA-01/INVENTORY-01 执行，保留 [GB300 历史验证范围](NVL-VALIDATION.md)。前阶段结果集中在[迁移历史](history/MIGRATION-HISTORY.md)。

## 工作阶段与退出条件

1. 冻结迁移基线：逐注册项清点厂商/型号/代际/角色、能力、默认路径、
   兼容入口、样本及已知缺口；NVL 的 compute/switch/power 全部计入。
2. 整改公共契约：同机型读写选路一致，修正错误厂商标识、只读动作边界、
   未实现能力声明和被隐藏的错误；先失败用例，再修复通过。
3. 厂商优先迁移：实现进入厂商目录，NVL 按 GB200/GB300 和角色登记。
   删除旧顶层导入兼容层和身份伪装，厂商内统一 generic/hgx/nvl；不调整无关端点/输出/超时。
   活动认证类标识一一迁移，不能靠改名扩大认证或历史例外。
4. 样本回归：使用所有现有归档，核对正常请求和完整结果；
   新增注册/选择及部分失败用例。保持原样本与校验和，不为目录迁移重采所有设备。
5. 列明剩余缺口：无样本、接口变化、控制效果、激活、交互和物理规模分开记录。
   默认只读，电源仅查状态；仅为未覆盖范围补采/安排授权实测。
6. 交付：完整 pytest 和 diff 检查通过；报告已迁移角色/厂商、
   回放样本/结果、兼容性和未验证范围后提交推送。

## NVL 覆盖检查

- 每个登记的 NVL 型号都有 compute_tray、nvswitch_tray、powershelf 三个角色槽。
- 原有 NVIDIA 交换设备、Delta/LiteOn/Flex/Megmeet 电源架及全部计算托盘入口均保留。
- 无厂商/型号匹配的实现保持受限回退，不继承计算节点写操作。
- 设备角色、显式资源 ID、BMC 与 NVOS/OS 凭据和接口分离。
- 不注册 NVSwitch 风扇命令；PSU/HSC 拓扑规则继续生效。
- 比对迁移前后注册、能力和样本回放，缺口不得消失或变成通过。
- 新增厂商/型号也按同样顺序操作，文档更新不能替代代码或硬件验证。

## 持续执行

后续新增和整改必须引用标准条目、更新对应注册及能力/证据范围，
优先使用已有样本，通过检查表执行。结构迁移完成不代表所有机型基础能力已完成；
已有失败和缺证据项继续跟踪，不伪造实机或规模验收。

## 当前 v1.7 落实范围

- SMC/Wistron/Lenovo GB300 的完整 powershelf 适配和布局各自放在机型目录；删除共用协议适配与跨厂商 powershelf 适配器对象。
- caps/subjects/transport 不导入厂商实现。HPE 账号、Dell racadm、NVIDIA NVOS 回到厂商目录；SMC/Aivres 启动计划及固件分页实现明确的通用接口。
- BIOS 与 Redfish 资料统一到 docs/hardware，保留源身份、已确认产品归属、原始响应、校验和、回放契约及证据缺口。
- 只维护 inventory.example.ini，包含厂商/机型分组、NVL 三角色、独立 BMC/NVOS 凭据、查询示例及未追回组件身份的明确占位。
- 同步更新中英文 README、开发指南、标准 v1.7、检查表、模板，检查本地链接、示例解析/选路、原始文件哈希、全部回放及安装包导入。
- node*=计算节点、nvsw*=NVL NVSwitch、ps*=NVL powershelf 不变；三家 GB300 既有验证不丢失，本次不新增实机认证，也不要求重做已不可用的环境。

按 CAP-CONSOLE 单列计算节点 nodeconsole 验收，记录受阻后端及缺失的交互证据。
