# nodetools 架构整改计划

基线为 1e3c0ce。本页跟踪迁移，当前只完成方案记录。运行行为以已发布的代码和示例为准。
[开发指南](DEVELOPMENT.md) · [English guide](DEVELOPMENT.en.md) · [BMC 适配计划](BMC-ADAPTATION-PLAN.md) · [适配标准](BMC-ADAPTATION-STANDARD.md)

## 为什么调整

旧 Shell 工具按厂商查找功能。当前选择逻辑分散在公共分派、代际、型号和能力分支中，HGX 精确适配还依赖 B300。
旧清单首列混用厂商和设备角色，未知标签可能落入 switch。现场 1008 条 Dell 记录的基本信息只有厂商、主机名、BMC 地址。
保留统一命令、并发、超时、凭据处理和离线回放，让日常配置和定位厂商实现都更直接。

## 目标布局

以下是 nodetools_runtime/oem/vendors/ 下的示意路径。文件按实际差异创建。

    dell/hgx/
      bios.py  boot.py  fan.py  power.py  racadm.py
      models/xe9780.py
    smc/nvl/
      gb200/compute_tray.py  gb200/nvswitch_tray.py  gb200/powershelf.py
      gb300/compute_tray.py  gb300/nvswitch_tray.py  gb300/powershelf.py

HGX 从厂商通用实现开始，仅覆盖型号差异。NVL 先选整机厂商和机型，再选角色。
例如只调整 SMC GB300 的 PowerShelf 时，验证 GB200 和另外两个角色仍沿用原行为。
允许局部重复，避免为消除重复引入跨代继承。PowerShelf 供应商在对应机型内部识别，同代可有不同供应商。

## 七阶段清单

每项完成后记录提交号、测试结果与未覆盖范围。有实机证据时链接对应记录。每阶段独立提交，保留可回退边界。

- [ ] 1. 新旧功能对照。逐项核对旧 tools/hc/nodetools 顶层入口、oem/ 下脚本、公共函数和新版实际调用链，包含依赖安装。每个动作分别标记等价、差异、缺失、明确不支持或待验证。先核对样本，再核对实现。
- [ ] 2. Inventory。实现下方导入与示例计划。逐个解析示例，检查分组选择、凭据继承、角色和最终适配器。重复导入应无变化。
- [ ] 3. 分派。集中处理历史别名与配置兼容。覆盖 HGX 无代际、精确型号、显式禁用、NVL 两代三角色和未知设备。核对正常读取的请求路径、次数与回退。
- [ ] 4. HGX。按第一阶段清单逐厂商整理，包括 Dell RACADM。验证型号覆盖、同厂其他型号和其他厂商，确认 Dell NVL 无 RACADM 依赖。
- [ ] 5. NVL。逐整机厂商和机型核对三角色，标明未支持项。测试不同组件供应商、身份冲突和跨代隔离。保留旧配置的目标选择。
- [ ] 6. 公共代码。逐项迁出 GBXX 默认业务和厂商特判，删除已无调用的注册和回退。对比迁移前后的命令、输出、错误和请求。未支持的控制动作零写入。
- [ ] 7. 验收。运行全套测试、样本回放和示例检查，更新双语文档与[支持目录](SUPPORTED_PLATFORMS.md)。按[检查表](NEW-MODEL-CHECKLIST.md)逐机型核验，包含 nodeconsole。实机缺口单列，不能用离线通过代替。

## 第一阶段记录格式

按厂商、平台、机型、角色和动作各记一行。以下是待核对的起点，后续扩展到所有 OEM。

| 范围 | 旧脚本与动作 | 新入口与实现位置 | 初步判断 | 证据或待办 |
| --- | --- | --- | --- | --- |
| Dell HGX | ins-racadm.sh 安装 | dell/racadm.py 调用封装 | 待核对 | 区分安装、检测和调用 |
| Dell HGX | nodebf3.dell 模式修改 | nodebios bf3-status | 功能差异 | 只读查询不能计为写入，见 [XE9780](DELL-XE9780.md) |

核对 BIOS 查改与应用、启动顺序与网络启动、日志查询与清除、风扇与电源、PSU、固件查询与升级、虚拟介质、BMC、用户、控制台、MAC、FRU 和监控。逐项记录权限、依赖、重启要求和错误行为。

## Inventory 迁移目标

保留 host=、组变量、节点覆盖和旧导入命令。主机行通常只列名称和 BMC 地址。组内共用凭据，独立 IPMI 账号可覆盖。
导入 hosts.list 时区分厂商、平台和角色，无法确定时明确报告。解析 passwd.sh 中支持的赋值，不执行脚本。保留人工设置，报告冲突，避免重复主机。
旧 NVL 配置保留 product_vendor 表示整机、oem 表示组件的含义。新简写由整机 OEM、平台、机型和角色定位，组件身份由适配器核实。两种写法须验证指向相同设备，遇到歧义停止写入。

| 目标文件 | 示例内容 |
| --- | --- |
| inventory.example.ini | 最小单厂商 HGX，compute 组设置 oem、platform、凭据 |
| examples/inventory/hgx.ini | 各厂商 HGX 基本配置 |
| examples/inventory/hgx-mixed.ini | 多厂商分组与凭据隔离 |
| examples/inventory/nvl.ini | 整机 OEM、platform=nvl、generation=gb300 和三角色 |
| examples/inventory/mixed.ini | HGX 与 NVL 混合、分组选择 |
| examples/inventory/advanced.ini | 独立账号、资源 ID、旧配置兼容和特殊覆盖 |

使用文档专用地址和占位凭据。保留[现有完整示例](../inventory.example.ini)的厂商和角色覆盖，迁移示例时同步调整索引和测试。
