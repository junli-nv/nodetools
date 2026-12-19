# 认证任务

- [认证新机型](new-model-onboarding.md)
- [补齐已有机型](existing-model-extension.md)
- [复验机型](model-revalidation.md)
- [检查固件兼容性](firmware-compatibility.md)
- [新增命令或能力](capability-extension.md)
- [离线回归](offline-regression.md)

## 验收流程

依据[标准](../BMC-ADAPTATION-STANDARD.md)和[核查表](../NEW-MODEL-CHECKLIST.md)，记录代码版本、机型、角色、固件、授权对象和窗口。先查归档。真机默认只读，电源仅查状态。控制、交互和批量操作按实际授权执行。提示词本身不授予权限。

按角色从 commands.arguments 的 NODE_PROGRAMS、SENSOR_COMMANDS、INFO_COMMANDS、config.INFO_ACTIONS 和管理命令解析器提取动作，与 audit.read_audit.cases_for(role) 逐项核对。检查选项和独立工具，解释差异。分别判定适用性、代码实现和验证证据。禁止直接批量执行登记的动作。

将 nodemacs 与接口、适配器、端口、BMC 和启动项原始数据核对。保留返回顺序、厂商字段、断链端口和 BF3 信息。仅补采缺少的依赖，结束真机访问前完成离线回放并清除敏感信息。

报告先写结论，再列对象及版本、分角色命令结果、自动测试、真机只读、实际写入与恢复、交互及批量验证。逐项说明缺少的 URI 或字段、影响、是否需要真机及原因、证据路径和后续动作。跳过和不适用单独记录。
