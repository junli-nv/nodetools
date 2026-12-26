# 文档索引 / Documentation index

从用途选择文档，现行规则、开发方法和历史证据分别维护。

| 用途 / Purpose | 文档 / Document | 维护职责 / Ownership |
| --- | --- | --- |
| 使用与安装 / Usage | [中文 README](../README.md) · [English README](../README.en.md) | 安装、命令、日常操作 |
| 厂商场景 / Scenarios | [用户手册](../userguide/README.md) | 从现场问题选择命令和验收方法 |
| 命令 / Commands | [命令参考](COMMANDS.md) · [English](COMMANDS.en.md) | 导入、查询、控制、回放及操作注意事项 |
| 批量分析 / Batch analysis | [批量日志分析](LOG-ANALYSIS.md) · [English](LOG-ANALYSIS.en.md) | Shell / bak |
| 现场排障 / Troubleshooting | [现场排障](TROUBLESHOOTING.md) · [English](TROUBLESHOOTING.en.md) | 证据、判读与复核 / Evidence and verification |
| GPU 服务器 / GPU servers | [BIOS 与 Linux CPU 调优](CPU-OPTIMIZATION.md) · [English](CPU-OPTIMIZATION.en.md) | 频率、NUMA、PCT 与验证 / Clocks, NUMA, PCT and validation |
| 库存示例 / Inventory | [唯一示例](../inventory.example.ini) | 按厂商/机型及 NVL 三角色照改；占位符须替换 |
| 支持范围 / Support | [支持目录](SUPPORTED_PLATFORMS.md) | 区分适配代码、逐能力实测与未覆盖范围 |
| 规范 / Requirements | [中文标准](BMC-ADAPTATION-STANDARD.md) · [English](BMC-ADAPTATION-STANDARD.en.md) | 唯一规范来源；条目、门槛、版本与例外 |
| 开发 / Implementation | [开发指南](DEVELOPMENT.md) · [English](DEVELOPMENT.en.md) | 模块职责、接口扩展和验证方法 |
| 代理执行 / Agent execution | [AGENTS.md](../AGENTS.md) · [English](../AGENTS.en.md) | 改动前阅读、执行约束、完成检查；引用规范而非另建标准 |
| 核查 / Checklist | [检查表](NEW-MODEL-CHECKLIST.md) · [English](NEW-MODEL-CHECKLIST.en.md) | 按规范条目执行，不额外定义门槛 |
| 报告模板 / Optional template | [空白模板](templates/new-model-onboarding.md) · [English](templates/new-model-onboarding.en.md) | 仅在任务需要报告时复制，不自动产生实机报告 |
| 迁移记录 / Refactoring | [七阶段结果](history/REFACTOR-PLAN.md) · [整改前基线](history/REFACTOR-BASELINE.md) · [旧脚本对照](OEM-CROSSWALK.md) | 追溯迁移范围与遗留差异 |
| Gigabyte | [接口与范围](GIGABYTE.md) · [English](GIGABYTE.en.md) | B300 / GB300 分派、厂商资料及待实机确认项 |
| Dell HGX / XE9780 | [操作手册](../userguide/DELL-XE9780.md) · [验证记录](DELL-XE9780.md) | 操作范围、实机结果及未验证项 |
| SMC HGX / B200 | [SYS-822GS-NBRT](hardware/smc/hgx/sys-822gs-nbrt/README.md) · [English](hardware/smc/hgx/sys-822gs-nbrt/README.en.md) | 机型差异、实测控制、恢复与快照范围 |
| 适配流程 / Adaptation workflow | [整改计划](BMC-ADAPTATION-PLAN.md) · [English](BMC-ADAPTATION-PLAN.en.md) | 阶段、退出条件、落实范围；不代替支持证据 |
| 原始资料 / Evidence | [资料布局](hardware/README.md) · [总索引](hardware/MANIFEST.json) | 按厂商/机型集中 BIOS 与 Redfish；保留原始内容、范围及校验和 |
| 精确请求 / Read certification | [certified-reads.json](certified-reads.json) | 逐能力、机型、固件的正常请求和回放契约 |
| 支持元数据 / Packaged support | [support-evidence.json](../nodetools_runtime/support/support-evidence.json) | CLI 发布的实测能力范围，与认证记录同步 |
| GB300 既有验证 / Prior validation | [范围说明](NVL-VALIDATION.md) · [English](NVL-VALIDATION.en.md) · [固定基线](NVL-VALIDATED-BASELINE.json) | 保留 SMC/Wistron/Lenovo 历史验证，不猜测未找回的组件绑定 |
| 实机验证 / Hardware validation | [验证记录](HARDWARE-VALIDATION.md) · [English](HARDWARE-VALIDATION.en.md) | 按验证日期记录机型、固件、结果及剩余缺口 |
| 迁移历史 / Migration history | [阶段记录](history/MIGRATION-HISTORY.md) · [English](history/MIGRATION-HISTORY.en.md) | 保留阶段性实现与结论，废弃结构不再作为现行要求 |
| 只读审计 / Read audits | [READ-AUDIT.md](READ-AUDIT.md) | 可重复工具用法、输出与凭据规则 |
| 介质网络 / Media networking | [排障指南](VIRTUAL-MEDIA-NETWORK.md) · [English](VIRTUAL-MEDIA-NETWORK.en.md) | nodevm 只读诊断、NAT、回程路由建议及已验证案例 |
| BMC 账号 / BMC users | [BMC-USERS.md](BMC-USERS.md) | 通过 OS SSH 管理账号的操作与验收边界 |

## 阅读顺序 / Reading order

新增或整改机型：标准 → 开发指南相关章节 → 既有资料与验证基线 → 检查表 → 实现与回归。
代理还须先读根 AGENTS.md。默认实机核查只读；电源只查状态。写操作遵循已有授权范围。
保存的样本优先用于离线验证；不能将只读样本、代码可选或自动测试等同于控制/性能/物理规模认证。

For model work, read the standard, relevant implementation sections, existing evidence
and validation baseline, then the checklist. Agents also read root AGENTS.md.
The Chinese standard is canonical; English requirements keep the same version and clause IDs.

## 同次更新 / Update together

文档采用客观、直接的技术表述，先说明结论和适用条件，再列出验证结果及待完成项。使用明确的要求、状态和范围描述，避免双重否定、对话式质问及重复辩解。中英文保持相同的事实、要求和验证范围。

根 README 仅维护项目用途、安装与最小配置、常用查询和文档入口。命令细节放在命令参考，实现与适配细节放在开发指南，机型与固件支持范围放在支持目录，实测结果和历史结论放在验证记录。仅在首页所述用途或快速上手流程变化时更新中英文 README；其他变更更新对应专题文档。
改变门槛时更新双语标准版本/条目、检查表、模板和 AGENTS 引用；
改变支持范围时更新认证/发布元数据、资料清单与严格回放。
移动资料须保持原始响应、BIOS JSON 和校验值；历史失败及证据缺口不能消失。

检查本地链接（含章节锚点）、版本/条目、路径和实际示例解析，运行完整 pytest 与 git diff --check。
文档检查验证内容一致性，设备验收依据对应实机记录。
测试数量和实机结果须关联明确的代码提交及验证范围，并记录在验证报告或交付说明中。

## 平台专题收录 / Platform notes

公共操作维护在命令参考，厂商特有工具、机型接口差异和恢复流程按实际内容建立专题；不按厂商品牌创建空文档。机型说明优先放在已有 hardware/<vendor>/<platform>/<model>/ 目录，并从本索引进入。Dell 与 Gigabyte 的既有专题保留原范围；实测结论和剩余缺口同时链接验证记录及对应证据。

Keep common operations in the command reference. Create vendor/model notes for concrete tools, interface differences and restoration procedures. Place model notes beside their hardware evidence and link them here. Preserve existing Dell/Gigabyte scope; do not create empty vendor pages or imply equal certification.

## 认证任务与提示词 / Qualification tasks

[中文](templates/procedure.md) · [English](templates/procedure.en.md)
