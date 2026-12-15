# 旧版功能对照 · 9a74960

[基线与证据缺口](REFACTOR-BASELINE.md) · [整改计划](REFACTOR-PLAN.md) · [Dell 实测](DELL-XE9780.md)

范围为 aihpc_val/tools/hc/nodetools 顶层工具、oem 全部文件和 sol 独立入口。未执行旧脚本。排除现场清单、密码、系统信息、说明文件和第三方 python3-hostlist 分发包。OEM 下的说明文件作为参考列出。旧文件名相对各节目录。

## 优先处理的行为差异

| 旧实现 | 新入口与结论 | 迁移要求 |
| --- | --- | --- |
| Dell nodebf3.dell 35、38 行建任务 | XE9780 的 bf3-status 只读，NVIDIA NVL 的 bf3 写另一组 BIOS 属性 | 保留查询，不将两者视作等价。控制另验机型、任务及生效条件 |
| Dell nodenetboot.dell 47–51 行含 jobqueue 和 powerup | nodenetboot prefer 暂存顺序，nodebios apply 建任务，jobs 查看 | 不隐式开机。分别验证 Current、Settings、作业及启动后的 BootCurrent |
| Aivres nodebios.avr 53 行、SMC nodebios.smc 44、67 行调用 ipmitool power cycle | BIOS 写入与重启分开验收 | 禁止恢复隐式重启 |
| Compal 39 行及 Netweb 52 行的 nodenetboot 含 ForceRestart | subjects/netboot.py 分开处理 pxe 与 prefer | 一次性引导、持久排序、重启分别核验，不补隐式重启 |
| Lenovo nodepower.lenovo 的 reseat 依赖 OneCLI | lenovo/hgx/onecli.py 调用 ospower acpower。另有 nodeipmi.lenovo、nodebf3.lenovo 的专用流程 | 不能以 cycle 代替，禁用时验证零写入 |
| GB200 nodeAC、nodereseat 和 DGX power_ac_cycle | NVIDIA NVL 校验 AuxPowerCycle，DGX 用 AuxPowerCycleForce。旧 Raw AC 与重新开机未通用化 | 禁止在公共层恢复先关机、失败猜测 Raw 或跨机型重试 |
| DGX nodefirmware.dgx 21、34、37 行使用 nvfwupd | nodefw show/status 可查，SMC 的 update 不能覆盖 DGX | 旧第 44 行仅提示 power cycle。DGX 升级路径缺失。独立核验包、目标、版本回读和重启窗口 |
| Aivres、Dell、SMC 的 nodeuser 与 SMC add_user.sh | nodeos HOSTS bmc 依赖 OS 访问，旧带外管理在 OS 不可达时无法直接替代 | 分开验收列举、添加、修改、删除和权限保留 |
| GB200 nodetime 的 NTP 与手工时钟 | nodebmc time --set 写 DateTime | 不承诺同步 NTP 配置 |
| 旧 NVSwitch、PowerShelf 监控与 FRU | 分项查询不保证原 CSV、字段和采样周期。nodefru 只取序列号 | 对齐单位、空值、顺序和缺失传感器。GPU 序列号另走 nodeinventory --gpu |

## 后续验证

- Inventory 先验证四个字段、三列导入、重复导入和冲突。登录凭据使用占位值。
- Compal、Netweb 的 GB200 NVSwitch 离线分派进入只读 RedfishDiscovery。保留写保护。跨代检查见 tests/test_nvl_product_roles.py 和 tests/test_oem_write_guards.py。
- Aivres clear 尝试清除 SEL 和 IDL，还会忽略 IPMI SEL 异常。成功返回不能证明全部清空。SMC 旧网络启动第 112 行含 GracefulRestart。新版 test_smc_netboot_status_is_read_only_and_pxe_stages_without_reset 覆盖无重启路径。
- 查询和写入分别验证权限。清日志不可回退。独立 SOL 工具只登记功能边界。缺口按调用点统计，公共函数与脚本可能对应同一需求。标有测试名的行指向 tests/test_subjects.py，验证范围仅限对应断言。

## 阅读方法

“待验证”表示有候选入口，未证明输入、输出或副作用等价。“差异”表示接口、依赖或行为改变。“缺口”表示未找到直接替代。“拒绝”表示有明确限制。引用行号以基线为准。旧依赖为非注释行中的工具或请求标记，连同函数库查阅。标记本身不证明动作已执行。
新版路径从 nodetools_runtime 开始。查询沿 cli → runtime → caps 或 subjects 进入适配器。表内方法为旧厂商标签对应的默认类解析结果，精确型号可覆盖。传感器还需对照固定路径和回退。确认状态以逐能力契约和实机记录为准。

共 198 个文件、366 行对照。待验证 246，旧版副本 16，差异 53，缺口 24，有测试 16，参考 3，拒绝 8。

## 顶层

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| gen_hosts.sh | 工具 | gen_hosts.sh · ../gen_hosts.sh | 待验证 | — |
| gen_passwd.sh | 工具 | gen_passwd.sh · ../gen_passwd.sh | 待验证 | — |
| ibswhc | 工具 | ibswhc · switch_cli.py | 待验证 | ssh |
| ibswmon | 工具 | ibswmon · switch_cli.py | 待验证 | ssh |
| ins-racadm.sh | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodealive | 查询 | nodealive · alive.py | 待验证 | ssh |
| nodebf3.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodebios.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodebmcinfo | 查询 | nodebmc info · subjects/management.py | 差异 | ipmitool |
| nodebmcreset | reset | nodebmc reset · subjects/management.py | 差异 | ipmitool |
| nodeboot | 引导 | nodeboot · subjects/boot.py | 待验证 | ipmitool |
| nodebootorder.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodecable | 查询 | 线缆诊断 | 缺口 | ssh |
| nodeconsole | SOL | nodeconsole · console.py | 待验证 | ipmitool |
| nodeeventlog.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodefan.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodeflapping | 查询 | 链路抖动 | 缺口 | ssh |
| nodefru.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodeinventory.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodeipmi.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodelist | 查询 | nodelist · cli.py | 待验证 | — |
| nodemacs.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodemon.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodemon.ipmi | 查询 | IPMI 专用监控 | 缺口 | ipmitool |
| nodenetboot.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodeping | 查询 | nodeping · cli.py | 待验证 | — |
| nodepower | IPMI power 参数转发 | nodepower · subjects/power.py | 待验证 | ipmitool |
| nodepsu.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodetemp.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodeuser.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| nodevm.dell | 同名入口 | 见 oem/dell | 旧版副本 | — |
| redfish_walker.py | 工具 | nodetools redfish dump · redfish_snapshot.py | 差异 | — |
| spxswcrun | 工具 | 任意交换机命令 | 缺口 | ssh |
| spxswhc | 工具 | spxswhc · switch_cli.py | 待验证 | ssh |
| spxswmon | 工具 | spxswmon · switch_cli.py | 待验证 | ssh |

## oem/aivres

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| nodebios.avr | pending | nodebios pending | 待验证 | PATCH, curl, ipmitool, jq |
| nodebios.avr | 查询 | nodebios · subjects/bios.py → AivresRedfish.bios | 待验证 | PATCH, curl, ipmitool, jq |
| nodebios.avr | base | nodebios · subjects/bios.py → AivresRedfish.bios | 差异 | PATCH, curl, ipmitool, jq |
| nodebootorder.avr | 查询 | nodebootorder · subjects/__init__.py → AivresRedfish.bootorder · test_aivres_bootorder_sorts_by_number | 有测试 | curl, jq |
| nodeeventlog.avr | sys | nodeeventlog bmc → SEL | 差异 | POST, curl, ipmitool, jq |
| nodeeventlog.avr | alarm | LogServices/Alarms | 缺口 | POST, curl, ipmitool, jq |
| nodeeventlog.avr | idl | nodeeventlog hmc → IDL | 差异 | POST, curl, ipmitool, jq |
| nodeeventlog.avr | 查询 | nodeeventlog · subjects/eventlog.py → AivresRedfish.eventlog | 待验证 | POST, curl, ipmitool, jq |
| nodeeventlog.avr | clear | nodeeventlog · subjects/eventlog.py → AivresRedfish.eventlog | 待验证 | POST, curl, ipmitool, jq |
| nodefan.avr | check | nodefan check | 待验证 | PATCH, curl, ipmitool, jq |
| nodefan.avr | 查询 | nodefan · caps/fan.py | 待验证 | PATCH, curl, ipmitool, jq |
| nodefan.avr | auto | nodefan · caps/fan.py → AivresRedfish.fan_control | 待验证 | PATCH, curl, ipmitool, jq |
| nodefan.avr | max | nodefan · caps/fan.py → AivresRedfish.fan_control | 待验证 | PATCH, curl, ipmitool, jq |
| nodefru.avr | 查询 | nodefru · subjects/management.py | 待验证 | curl, jq |
| nodeinventory.avr | 查询 | nodeinventory · subjects/inventory.py → AivresRedfish.firmware_inventory | 待验证 | curl, jq |
| nodemacs.avr | 查询 | nodemacs · subjects/__init__.py → AivresRedfish.macs | 待验证 | curl, jq |
| nodemon.avr | 查询 | nodemon · caps/monitor.py | 待验证 | curl, jq |
| nodepower.avr | 查询 | nodepower · subjects/power.py · test_aivres_power_status_is_normalized | 有测试 | POST, curl, ipmitool, jq |
| nodepower.avr | on | nodepower · subjects/power.py | 待验证 | POST, curl, ipmitool, jq |
| nodepower.avr | off | nodepower · subjects/power.py | 待验证 | POST, curl, ipmitool, jq |
| nodepower.avr | reset | nodepower · subjects/power.py · test_aivres_power_reset_posts_system_1 | 有测试 | POST, curl, ipmitool, jq |
| nodepower.avr | reseat | nodepower · subjects/power.py | 待验证 | POST, curl, ipmitool, jq |
| nodepsu.avr | 查询 | nodepsu · caps/psu.py | 待验证 | curl, jq |
| nodeuser.avr | 查询 | nodeos HOSTS bmc · bmc_user_cli.py | 差异 | curl, ipmitool, jq |
| nodeuser.avr | add | nodeos HOSTS bmc · bmc_user_cli.py | 差异 | curl, ipmitool, jq |
| nodeuser.avr | del | nodeos HOSTS bmc · bmc_user_cli.py | 差异 | curl, ipmitool, jq |
| nodevm.avr | media | nodevm media | 待验证 | POST, curl, jq |
| nodevm.avr | 查询 | nodevm · subjects/vm.py → AivresRedfish.vm | 待验证 | POST, curl, jq |
| nodevm.avr | mount | nodevm · subjects/vm.py → AivresRedfish.vm · test_vm_aivres_mount_parses_nfs_uri | 有测试 | POST, curl, jq |
| nodevm.avr | umount | nodevm · subjects/vm.py → AivresRedfish.vm | 待验证 | POST, curl, jq |
| nodevm.avr | insert | nodevm · subjects/vm.py → AivresRedfish.vm | 待验证 | POST, curl, jq |
| nodevm.avr | eject | nodevm · subjects/vm.py → AivresRedfish.vm | 待验证 | POST, curl, jq |
| vmm_poc.sh | 工具 | nodevm · subjects/vm.py | 差异 | POST, curl, jq |

## oem/ami

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| nodebios.ami | 查询 | nodebios · subjects/bios.py → Ami.bios | 待验证 | curl, jq |
| nodebootorder.ami | 查询 | nodebootorder · subjects/__init__.py → Oem.bootorder · test_bootorder_ami_comma_unquoted | 有测试 | curl, jq |
| nodeeventlog.ami | 查询 | nodeeventlog · subjects/eventlog.py → Ami.eventlog | 待验证 | POST, curl, ipmitool, jq |
| nodeeventlog.ami | clear | nodeeventlog · subjects/eventlog.py → Ami.eventlog | 待验证 | POST, curl, ipmitool, jq |
| nodefan.ami | 查询 | nodefan · caps/fan.py | 待验证 | ipmitool |
| nodefan.ami | auto | nodefan · caps/fan.py → Oem.fan_control | 待验证 | ipmitool |
| nodefan.ami | max | nodefan · caps/fan.py → Oem.fan_control | 待验证 | ipmitool |
| nodefru.ami | 查询 | nodefru · subjects/management.py | 待验证 | curl, jq |
| nodeinventory.ami | 查询 | nodeinventory · subjects/inventory.py → Ami.firmware_inventory | 待验证 | curl, jq |
| nodemacs.ami | 查询 | nodemacs · subjects/__init__.py → Ami.macs | 待验证 | curl, jq |
| nodemon.ami | 查询 | nodemon · caps/monitor.py | 待验证 | curl, ipmitool, jq |
| nodepsu.ami | 查询 | nodepsu · caps/psu.py | 待验证 | curl, jq |

## oem/byd

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| nodebios.byd | 查询 | nodebios · subjects/bios.py → Byd.bios | 待验证 | curl, jq |
| nodebootorder.byd | 查询 | nodebootorder · subjects/__init__.py → Oem.bootorder | 待验证 | curl, jq |
| nodeeventlog.byd | 查询 | nodeeventlog · subjects/eventlog.py → Byd.eventlog | 待验证 | ipmitool |
| nodeeventlog.byd | clear | nodeeventlog · subjects/eventlog.py → Byd.eventlog | 待验证 | ipmitool |
| nodefan.byd | 查询 | nodefan · caps/fan.py | 待验证 | ipmitool |
| nodefan.byd | auto | nodefan · caps/fan.py → Oem.fan_control | 待验证 | ipmitool |
| nodefan.byd | max | nodefan · caps/fan.py → Oem.fan_control | 待验证 | ipmitool |
| nodefru.byd | 查询 | nodefru · subjects/management.py | 待验证 | curl, jq |
| nodeinventory.byd | 查询 | nodeinventory · subjects/inventory.py → Oem.firmware_inventory | 待验证 | curl, jq |
| nodemacs.byd | 查询 | nodemacs · subjects/__init__.py → Byd.macs | 待验证 | curl, jq |
| nodemon.byd | 查询 | nodemon · caps/monitor.py | 待验证 | ipmitool |

## oem/compal

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| export_web_sel.py | 工具 | Web SEL 导出，另核 nodeeventlog | 缺口 | — |
| nodebf3.md | 查询 | Compal BF3 操作说明 | 参考 | — |
| nodebios.cpl | 查询 | nodebios · subjects/bios.py → Compal.bios · test_compal_bios_status_filters_and_sorts | 有测试 | PATCH, curl, jq |
| nodebios.cpl | base | nodebios · subjects/bios.py → Compal.bios | 差异 | PATCH, curl, jq |
| nodebootorder.cpl | 查询 | nodebootorder · subjects/__init__.py → Oem.bootorder | 待验证 | curl, jq |
| nodeeventlog.cpl | 查询 | nodeeventlog · subjects/eventlog.py → Compal.eventlog | 待验证 | POST, curl, ipmitool, jq |
| nodeeventlog.cpl | clear | nodeeventlog · subjects/eventlog.py → Compal.eventlog | 待验证 | POST, curl, ipmitool, jq |
| nodefan.cpl | check | nodefan check | 待验证 | curl, ipmitool, jq |
| nodefan.cpl | 查询 | nodefan · caps/fan.py | 待验证 | curl, ipmitool, jq |
| nodefan.cpl | auto | nodefan · caps/fan.py → Oem.fan_control | 待验证 | curl, ipmitool, jq |
| nodefan.cpl | max | nodefan · caps/fan.py → Oem.fan_control | 待验证 | curl, ipmitool, jq |
| nodefru.cpl | 查询 | nodefru · subjects/management.py | 待验证 | curl, jq |
| nodeinventory.cpl | 查询 | nodeinventory · subjects/inventory.py → Compal.firmware_inventory | 待验证 | curl, jq |
| nodemacs.cpl | 查询 | nodemacs · subjects/__init__.py → Compal.macs | 待验证 | curl, jq |
| nodemon.cpl | 查询 | nodemon · caps/monitor.py | 待验证 | curl, jq |
| nodenetboot.cpl | 网络引导 | nodenetboot · subjects/netboot.py → Oem.netboot | 差异 | PATCH, POST, curl, jq |
| nodepsu.cpl | 查询 | nodepsu · caps/psu.py | 待验证 | curl, jq |
| nodetasks.cpl | 查询 | nodetask · subjects/management.py | 差异 | curl, jq |
| nodevm.cpl | 查询 | nodevm · subjects/vm.py → Compal.vm | 待验证 | DELETE, POST, curl, jq |
| nodevm.cpl | enable | nodevm · subjects/vm.py → Compal.vm | 待验证 | DELETE, POST, curl, jq |
| nodevm.cpl | insert | nodevm · subjects/vm.py → Compal.vm · test_vm_compal_insert_posts_cd1 | 有测试 | DELETE, POST, curl, jq |
| nodevm.cpl | eject | nodevm · subjects/vm.py → Compal.vm | 待验证 | DELETE, POST, curl, jq |
| nodevm.cpl | stop | nodevm · subjects/vm.py → Compal.vm | 待验证 | DELETE, POST, curl, jq |
| nvswpower.cpl | 查询 | RedfishDiscovery.nvswitch_power | 待验证 | POST, curl, jq |
| nvswpower.cpl | on | RedfishDiscovery.nvswitch_power | 拒绝 | POST, curl, jq |
| nvswpower.cpl | off | RedfishDiscovery.nvswitch_power | 拒绝 | POST, curl, jq |
| nvswpower.cpl | cycle | RedfishDiscovery.nvswitch_power | 拒绝 | POST, curl, jq |
| nvswpower.cpl | reseat | RedfishDiscovery.nvswitch_power | 拒绝 | POST, curl, jq |
| webclient.py | 工具 | Compal Web 会话 | 缺口 | DELETE, POST |

## oem/dell

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| ins-racadm.sh | 工具 | dell/hgx/ins-racadm.sh | 差异 | racadm |
| nodebf3.dell | nic | 模式写入与任务 | 缺口 | racadm |
| nodebf3.dell | 查询 | nodebios bf3-status · dell/xe9780.py | 差异 | racadm |
| nodebios.dell | 查询 | nodebios · subjects/bios.py → Dell.bios | 待验证 | racadm |
| nodebootorder.dell | 查询 | nodebootorder · subjects/__init__.py → Oem.bootorder · test_bootorder_dell_two_fields | 有测试 | curl, jq |
| nodeeventlog.dell | 查询 | nodeeventlog · subjects/eventlog.py → Dell.eventlog | 待验证 | POST, curl, jq |
| nodeeventlog.dell | clear | nodeeventlog · subjects/eventlog.py → Dell.eventlog · test_eventlog_dell_posts_clear | 有测试 | POST, curl, jq |
| nodefan.dell | check | nodefan check | 待验证 | curl, ipmitool, jq, racadm |
| nodefan.dell | 查询 | nodefan · caps/fan.py | 待验证 | curl, ipmitool, jq, racadm |
| nodefan.dell | auto | nodefan · caps/fan.py → Dell.fan_control | 待验证 | curl, ipmitool, jq, racadm |
| nodefan.dell | max | nodefan · caps/fan.py → Dell.fan_control | 待验证 | curl, ipmitool, jq, racadm |
| nodefru.dell | 查询 | nodefru · subjects/management.py | 待验证 | curl, jq |
| nodeinventory.dell | 查询 | nodeinventory · subjects/inventory.py → Oem.firmware_inventory | 待验证 | racadm |
| nodeipmi.dell | IPMI配置 | nodebmc ipmi · subjects/management.py | 差异 | racadm |
| nodemacs.dell | 查询 | nodemacs · subjects/__init__.py → Dell.macs | 待验证 | curl, jq |
| nodemon.dell | 查询 | nodemon · caps/monitor.py | 待验证 | curl, jq, racadm |
| nodenetboot.dell | mac | nodenetboot · subjects/netboot.py → Dell.netboot | 差异 | curl, jq, racadm |
| nodenetboot.dell | net | nodenetboot · subjects/netboot.py → Dell.netboot | 差异 | curl, jq, racadm |
| nodenetboot.dell | 任务 | nodenetboot · subjects/netboot.py → Dell.netboot | 差异 | curl, jq, racadm |
| nodepsu.dell | 查询 | nodepsu · caps/psu.py | 待验证 | curl, jq, racadm |
| nodepsu.dell | failover | nodepsu policy failover · dell/power_policy.py | 差异 | curl, jq, racadm |
| nodepsu.dell | nm | nodepsu policy nm · dell/power_policy.py | 差异 | curl, jq, racadm |
| nodepsu.dell | max | nodepsu policy max · dell/power_policy.py | 差异 | curl, jq, racadm |
| nodetemp.dell | 查询 | nodetemp · caps/temp.py | 待验证 | ipmitool |
| nodeuser.dell | 写入 | nodeos HOSTS bmc moduser | 差异 | racadm |
| nodeuser.dell | 查询 | nodeos HOSTS bmc · bmc_user_cli.py | 差异 | racadm |
| nodevm.dell | 查询 | nodevm · subjects/vm.py → Dell.vm | 待验证 | racadm |
| nodevm.dell | enable | nodevm · subjects/vm.py → Dell.vm | 待验证 | racadm |
| nodevm.dell | mount | nodevm · subjects/vm.py → Dell.vm | 待验证 | racadm |
| nodevm.dell | umount | nodevm · subjects/vm.py → Dell.vm | 待验证 | racadm |
| nodevm.dell | lic | nodevm · subjects/vm.py → Dell.vm | 待验证 | racadm |

## oem/dgx

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| func-dgx.sh | query_hgx_bmc_log_dgx | nodeeventlog | 待验证 | 见函数体 |
| func-dgx.sh | clear_hgx_bmc_log_dgx | nodeeventlog | 待验证 | 见函数体 |
| func-dgx.sh | query_sys_bmc_log_dgx | nodeeventlog | 待验证 | 见函数体 |
| func-dgx.sh | clear_sys_bmc_log_dgx | nodeeventlog | 待验证 | 见函数体 |
| func-dgx.sh | query_dgx_macs | nodemacs | 待验证 | 见函数体 |
| func-dgx.sh | query_dgx_bootorder | nodebootorder | 待验证 | 见函数体 |
| func-dgx.sh | network_boot_dgx | nodenetboot | 待验证 | 见函数体 |
| func-dgx.sh | sensors | 缺口 | 缺口 | 见函数体 |
| func-dgx.sh | query_gpu_uuid_sn | nodeinventory --gpu | 待验证 | 见函数体 |
| func-dgx.sh | query_firmware | nodefw show | 待验证 | 见函数体 |
| func-dgx.sh | power_ac_cycle | nodepower · test_power_dgx_reseat_uses_aux_power_cycle_force | 有测试 | 见函数体 |
| func-dgx.sh | power_graceful_shutdown | nodepower off（需核对断电语义） | 待验证 | 见函数体 |
| func-dgx.sh | power_force_off | nodepower off（需核对断电语义） | 待验证 | 见函数体 |
| func-dgx.sh | power_on | nodepower | 待验证 | 见函数体 |
| func-dgx.sh | power_cycle | nodepower | 待验证 | 见函数体 |
| func-dgx.sh | power_status | nodepower | 待验证 | 见函数体 |
| func-dgx.sh | hmc_graceful_restart | 缺口 | 缺口 | 见函数体 |
| func-dgx.sh | hmc_force_restart | 缺口 | 缺口 | 见函数体 |
| func-dgx.sh | bmc_restart | nodebmc reset | 待验证 | 见函数体 |
| func-dgx.sh | add_user | nodeos HOSTS bmc | 待验证 | 见函数体 |
| func-dgx.sh | update_passwd | nodeos HOSTS bmc | 待验证 | 见函数体 |
| func-dgx.sh | enable_ipmi | nodebmc ipmi | 待验证 | 见函数体 |
| func-dgx.sh | check_ipmi | nodebmc ipmi | 待验证 | 见函数体 |
| func-dgx.sh | get_serial_number | nodefru | 待验证 | 见函数体 |
| func-dgx.sh | get_task_status | nodetask | 待验证 | 见函数体 |
| nodebios.dgx | 查询 | nodebios · subjects/bios.py → DgxRedfish.bios | 待验证 | curl, jq |
| nodebootorder.dgx | 查询 | nodebootorder · subjects/__init__.py → Oem.bootorder | 待验证 | curl, jq |
| nodeeventlog.dgx | 查询 | nodeeventlog · subjects/eventlog.py → DgxRedfish.eventlog | 待验证 | POST, curl, jq |
| nodeeventlog.dgx | clear | nodeeventlog · subjects/eventlog.py → DgxRedfish.eventlog | 待验证 | POST, curl, jq |
| nodefan.dgx | 查询 | nodefan · caps/fan.py | 待验证 | ipmitool |
| nodefan.dgx | auto | nodefan · caps/fan.py → Oem.fan_control | 待验证 | ipmitool |
| nodefan.dgx | max | nodefan · caps/fan.py → Oem.fan_control | 待验证 | ipmitool |
| nodefirmware.dgx | 升级 | DGX nvfwupd，版本读取见 nodefw show | 缺口 | nvfwupd |
| nodefru.dgx | 查询 | nodefru · subjects/management.py | 待验证 | curl, jq |
| nodeinventory.dgx | 查询 | nodeinventory · subjects/inventory.py → DgxRedfish.firmware_inventory | 待验证 | curl, jq |
| nodemacs.dgx | 查询 | nodemacs · subjects/__init__.py → DgxRedfish.macs | 待验证 | curl, jq |
| nodemon.dgx | 查询 | nodemon · caps/monitor.py | 待验证 | curl, jq |
| nodepsu.dgx | 查询 | nodepsu · caps/psu.py | 待验证 | curl, jq |

## oem/gb200

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| func.sh | query_hgx_bmc_log_gb200 | nodeeventlog | 待验证 | 见函数体 |
| func.sh | clear_hgx_bmc_log_gb200 | nodeeventlog | 待验证 | 见函数体 |
| func.sh | query_sys_bmc_log_gb200 | nodeeventlog | 待验证 | 见函数体 |
| func.sh | clear_sys_bmc_log_gb200 | nodeeventlog | 待验证 | 见函数体 |
| func.sh | reseat_gb200 | nodepower | 待验证 | 见函数体 |
| func.sh | query_bios_current_settings | nodebios | 待验证 | 见函数体 |
| func.sh | configure_bf3 | nodebios | 待验证 | 见函数体 |
| func.sh | query_gb200_macs | nodemacs | 待验证 | 见函数体 |
| func.sh | query_gb200_bootorder | nodebootorder | 待验证 | 见函数体 |
| func.sh | network_boot_gb200 | nodenetboot | 待验证 | 见函数体 |
| func.sh | sensors | 缺口 | 缺口 | 见函数体 |
| func.sh | query_gpu_uuid_sn | nodeinventory --gpu | 待验证 | 见函数体 |
| func.sh | query_firmware | nodefw show | 待验证 | 见函数体 |
| func.sh | power_ac_cycle | nodepower | 待验证 | 见函数体 |
| func.sh | power_graceful_shutdown | nodepower off（需核对断电语义） | 待验证 | 见函数体 |
| func.sh | power_force_off | nodepower off（需核对断电语义） | 待验证 | 见函数体 |
| func.sh | power_on | nodepower | 待验证 | 见函数体 |
| func.sh | power_cycle | nodepower | 待验证 | 见函数体 |
| func.sh | power_status | nodepower | 待验证 | 见函数体 |
| func.sh | hmc_graceful_restart | 缺口 | 缺口 | 见函数体 |
| func.sh | hmc_force_restart | 缺口 | 缺口 | 见函数体 |
| func.sh | bmc_restart | nodebmc reset | 待验证 | 见函数体 |
| func.sh | add_user | nodeos HOSTS bmc | 待验证 | 见函数体 |
| func.sh | update_passwd | nodeos HOSTS bmc | 待验证 | 见函数体 |
| func.sh | enable_ipmi | nodebmc ipmi | 待验证 | 见函数体 |
| func.sh | check_ipmi | nodebmc ipmi | 待验证 | 见函数体 |
| func.sh | get_serial_number | nodefru | 待验证 | 见函数体 |
| func.sh | get_task_status | nodetask | 待验证 | 见函数体 |
| nodeAC | AUX 电源操作 | nodepower reseat · oem/vendors/nvidia/nvl/common.py | 差异 | ipmitool |
| nodebf3 | BF3配置 | nodebios bf3 → NvidiaNvl.bios_bf3 | 差异 | — |
| nodebios | 查询 | nodebios · subjects/bios.py → Oem.bios | 待验证 | — |
| nodebootorder | 查询 | nodebootorder · subjects/__init__.py → Oem.bootorder | 待验证 | — |
| nodeeventlog | bmc | nodeeventlog bmc | 待验证 | — |
| nodeeventlog | hmc | nodeeventlog hmc | 待验证 | — |
| nodeeventlog | 查询 | nodeeventlog · subjects/eventlog.py → Oem.eventlog | 待验证 | — |
| nodeeventlog | clear | nodeeventlog · subjects/eventlog.py → Oem.eventlog | 待验证 | — |
| nodefan | check | nodefan check | 待验证 | curl, ipmitool, jq |
| nodefan | 查询 | nodefan · caps/fan.py | 待验证 | curl, ipmitool, jq |
| nodefan | auto | nodefan · caps/fan.py → Oem.fan_control | 待验证 | curl, ipmitool, jq |
| nodefan | max | nodefan · caps/fan.py → Oem.fan_control | 待验证 | curl, ipmitool, jq |
| nodefru | 查询 | nodefru · subjects/management.py | 待验证 | — |
| nodegpusn | 查询 | nodeinventory --gpu · subjects/inventory.py | 差异 | — |
| nodeinventory | 查询 | nodeinventory · subjects/inventory.py → Oem.firmware_inventory | 待验证 | — |
| nodemacs | 查询 | nodemacs · subjects/__init__.py → Oem.macs | 待验证 | — |
| nodemon | 查询 | nodemon · caps/monitor.py | 待验证 | curl, jq |
| nodemon.v2 | 查询 | nodemon · caps/monitor.py | 差异 | curl, jq |
| nodemon_nvlink | 查询 | NVLink 专用监控 | 缺口 | curl, jq |
| nodenetboot | 网络引导 | nodenetboot · subjects/netboot.py → Oem.netboot | 差异 | — |
| nodepsu | 查询 | nodepsu · caps/psu.py | 待验证 | curl, jq |
| nodereseat | AUX 电源操作 | nodepower reseat · oem/vendors/nvidia/nvl/common.py | 差异 | — |
| nodesensors | 查询 | 完整 MetricReports 导出，caps/temp.py 仅取部分指标 | 缺口 | — |
| nodetasks | 查询 | nodetask · subjects/management.py | 差异 | curl, jq |
| nodetime | 查询 | nodebmc time · subjects/management.py | 差异 | PATCH, curl, jq |
| nodetime | manual | nodebmc time --set · subjects/management.py | 差异 | PATCH, curl, jq |
| nodetime | NTP | 未找到 NTP 配置入口 | 缺口 | PATCH, curl, jq |
| nodevm | 查询 | nodevm · subjects/vm.py → AmiVirtualMedia.vm | 待验证 | POST, curl, jq |
| nodevm | enable | nodevm · subjects/vm.py → AmiVirtualMedia.vm | 待验证 | POST, curl, jq |
| nodevm | mount | nodevm · subjects/vm.py → AmiVirtualMedia.vm | 待验证 | POST, curl, jq |
| nodevm | eject | nodevm · subjects/vm.py → AmiVirtualMedia.vm | 待验证 | POST, curl, jq |
| nvsweventlog | 查询 | nvsweventlog · subjects/eventlog.py → Oem.infrastructure_eventlog | 待验证 | POST, curl, jq |
| nvsweventlog | clear | nvsweventlog · subjects/eventlog.py → Oem.infrastructure_eventlog | 待验证 | POST, curl, jq |
| nvswhc | 查询 | nvswhc · switch_cli.py | 待验证 | ssh |
| nvswinventory | 查询 | nvswinventory · subjects/inventory.py → Oem.infrastructure_inventory | 待验证 | curl, jq |
| nvswmon | 查询 | nvswtemp + nvswpsu · caps/temp.py | 差异 | curl, jq |
| nvswpower | 查询 | nvswpower · subjects/power.py → Oem.nvswitch_power | 待验证 | POST, curl, jq |
| nvswpower | on | nvswpower · subjects/power.py → Oem.nvswitch_power | 待验证 | POST, curl, jq |
| nvswpower | off | nvswpower · subjects/power.py → Oem.nvswitch_power | 待验证 | POST, curl, jq |
| nvswpower | cycle | nvswpower · subjects/power.py → Oem.nvswitch_power · test_power_nvsw_cycle_posts_reset | 有测试 | POST, curl, jq |
| nvswuphy | status | nvswuphy · switch_cli.py | 待验证 | ssh |
| nvswuphy | enable | nvswuphy · switch_cli.py | 待验证 | ssh |
| pseventlog | 查询 | pseventlog · subjects/eventlog.py → Oem.infrastructure_eventlog | 待验证 | POST, curl, jq |
| pseventlog | clear | pseventlog · subjects/eventlog.py → Oem.infrastructure_eventlog | 待验证 | POST, curl, jq |
| psinventory | 查询 | psinventory · subjects/inventory.py → Oem.infrastructure_inventory | 待验证 | curl, jq |
| psmon | 查询 | psfan + pstemp + pspsu · caps/psu.py | 差异 | curl, jq |
| pspower | 查询 | pspower · subjects/power.py → Oem.powershelf_power | 待验证 | POST, curl, jq |
| pspower | on | pspower · subjects/power.py → Oem.powershelf_power | 待验证 | POST, curl, jq |
| pspower | off | pspower · subjects/power.py → Oem.powershelf_power | 待验证 | POST, curl, jq |
| pspower | cycle | pspower · subjects/power.py → Oem.powershelf_power | 待验证 | POST, curl, jq |
| pspsu | 查询 | pspsu · caps/psu.py | 待验证 | curl, jq |

## oem/gigabyte

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| nodebios.giga | 查询 | nodebios · subjects/bios.py → Gigabyte.bios | 待验证 | curl, jq |
| nodebootorder.giga | 查询 | nodebootorder · subjects/__init__.py → Oem.bootorder | 待验证 | curl, jq |
| nodeeventlog.giga | 查询 | nodeeventlog · subjects/eventlog.py → Gigabyte.eventlog | 待验证 | POST, curl, ipmitool, jq |
| nodeeventlog.giga | clear | nodeeventlog · subjects/eventlog.py → Gigabyte.eventlog | 待验证 | POST, curl, ipmitool, jq |
| nodefan.giga | check | nodefan check | 待验证 | curl, ipmitool, jq |
| nodefan.giga | 查询 | nodefan · caps/fan.py | 待验证 | curl, ipmitool, jq |
| nodefan.giga | auto | nodefan · caps/fan.py → Oem.fan_control | 待验证 | curl, ipmitool, jq |
| nodefan.giga | max | nodefan · caps/fan.py → Oem.fan_control | 待验证 | curl, ipmitool, jq |
| nodefru.giga | 查询 | nodefru · subjects/management.py | 待验证 | curl, jq |
| nodeinventory.giga | 查询 | nodeinventory · subjects/inventory.py → Gigabyte.firmware_inventory | 待验证 | curl, jq |
| nodemacs.giga | 查询 | nodemacs · subjects/__init__.py → Gigabyte.macs | 待验证 | curl, jq |
| nodemon.giga | 查询 | nodemon · caps/monitor.py | 待验证 | curl, ipmitool, jq |
| nodepsu.giga | 查询 | nodepsu · caps/psu.py | 待验证 | curl, jq |

## oem/lenovo

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| configure-ipmi.md | 工具 | Lenovo IPMI 说明 | 参考 | OneCli, curl, ipmitool, jq, onecli, ssh |
| confluent.sh | 工具 | Confluent 部署 | 缺口 | ipmitool, jq, ssh |
| nodebf3.lenovo | BF3配置 | OneCLI 专用设置 | 缺口 | PATCH, curl, jq, onecli |
| nodebios.lenovo | 查询 | nodebios · subjects/bios.py → Lenovo.bios | 待验证 | PATCH, curl, jq, onecli |
| nodebios.lenovo | base | nodebios · subjects/bios.py → Lenovo.bios | 差异 | PATCH, curl, jq, onecli |
| nodebootorder.lenovo | 查询 | nodebootorder · subjects/__init__.py → Oem.bootorder | 待验证 | curl, jq |
| nodeeventlog.lenovo | 查询 | nodeeventlog · subjects/eventlog.py → Lenovo.eventlog | 待验证 | POST, curl, jq |
| nodeeventlog.lenovo | clear | nodeeventlog · subjects/eventlog.py → Lenovo.eventlog | 待验证 | POST, curl, jq |
| nodefan.lenovo | 查询 | nodefan · caps/fan.py | 待验证 | PATCH, curl, jq |
| nodefan.lenovo | auto | nodefan · caps/fan.py → Lenovo.fan_control | 待验证 | PATCH, curl, jq |
| nodefan.lenovo | max | nodefan · caps/fan.py → Lenovo.fan_control | 待验证 | PATCH, curl, jq |
| nodefru.lenovo | 查询 | nodefru · subjects/management.py | 待验证 | curl, jq |
| nodeinventory.lenovo | 查询 | nodeinventory · subjects/inventory.py → Lenovo.firmware_inventory | 待验证 | curl, jq |
| nodeipmi.lenovo | IPMI配置 | nodebmc ipmi · 无 OneCLI 流程 | 差异 | ipmitool, onecli |
| nodemacs.lenovo | 查询 | nodemacs · subjects/__init__.py → Lenovo.macs | 待验证 | curl, jq |
| nodemon.lenovo | 查询 | nodemon · caps/monitor.py | 待验证 | curl, jq |
| nodenetboot.lenovo | 网络引导 | nodenetboot · subjects/netboot.py → Lenovo.netboot | 差异 | PATCH, curl, jq |
| nodepower.lenovo | 查询 | nodepower · subjects/power.py | 待验证 | POST, curl, jq, onecli |
| nodepower.lenovo | cycle | nodepower · subjects/power.py · test_power_lenovo_cycle_reads_state | 有测试 | POST, curl, jq, onecli |
| nodepower.lenovo | reseat | lenovo/hgx/onecli.py · power | 离线通过，实机待验证 | POST, curl, jq, onecli |
| nodepsu.lenovo | 查询 | nodepsu · caps/psu.py | 待验证 | curl, jq |
| nodetasks.lenovo | 查询 | nodetask · subjects/management.py | 差异 | curl, jq |
| spec.md | 工具 | Lenovo 规格 | 参考 | — |

## oem/netweb

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| nodebios.nw | 查询 | nodebios · subjects/bios.py → Netweb.bios | 待验证 | PATCH, curl, jq |
| nodebios.nw | base | nodebios · subjects/bios.py → Netweb.bios | 差异 | PATCH, curl, jq |
| nodebootorder.nw | 查询 | nodebootorder · subjects/__init__.py → Oem.bootorder · test_netweb_bootorder_system_0 | 有测试 | curl, jq |
| nodeeventlog.nw | 查询 | nodeeventlog · subjects/eventlog.py → Netweb.eventlog · test_netweb_eventlog_sensor_number | 有测试 | POST, curl, jq |
| nodeeventlog.nw | clear | nodeeventlog · subjects/eventlog.py → Netweb.eventlog | 待验证 | POST, curl, jq |
| nodefan.nw | 查询 | nodefan · caps/fan.py | 待验证 | ipmitool |
| nodefan.nw | auto | nodefan · caps/fan.py → Oem.fan_control | 待验证 | ipmitool |
| nodefan.nw | max | nodefan · caps/fan.py → Oem.fan_control | 待验证 | ipmitool |
| nodefan.nw | low | nodefan · caps/fan.py → Oem.fan_control | 待验证 | ipmitool |
| nodefan.nw | opt | nodefan · caps/fan.py → Oem.fan_control | 待验证 | ipmitool |
| nodefru.nw | 查询 | nodefru · subjects/management.py | 待验证 | curl, jq |
| nodeinventory.nw | 查询 | nodeinventory · subjects/inventory.py → Netweb.firmware_inventory | 待验证 | curl, jq |
| nodemacs.nw | 查询 | nodemacs · subjects/__init__.py → Netweb.macs | 待验证 | curl, jq |
| nodemon.nw | 查询 | nodemon · caps/monitor.py | 待验证 | curl, jq |
| nodenetboot.nw | 网络引导 | nodenetboot · subjects/netboot.py → Oem.netboot | 差异 | PATCH, POST, curl, jq |
| nodepsu.nw | 查询 | nodepsu · caps/psu.py | 待验证 | curl, jq |
| nodetasks.nw | 查询 | nodetask · subjects/management.py | 差异 | curl, jq |
| nodevm.nw | 查询 | nodevm · subjects/vm.py → Netweb.vm | 待验证 | POST, curl, jq |
| nodevm.nw | enable | nodevm · subjects/vm.py → Netweb.vm · test_vm_netweb_enable_then_status | 有测试 | POST, curl, jq |
| nodevm.nw | insert | nodevm · subjects/vm.py → Netweb.vm | 待验证 | POST, curl, jq |
| nodevm.nw | eject | nodevm · subjects/vm.py → Netweb.vm | 待验证 | POST, curl, jq |
| nvswpower.nw | 查询 | RedfishDiscovery.nvswitch_power | 待验证 | POST, curl, jq |
| nvswpower.nw | on | RedfishDiscovery.nvswitch_power | 拒绝 | POST, curl, jq |
| nvswpower.nw | off | RedfishDiscovery.nvswitch_power | 拒绝 | POST, curl, jq |
| nvswpower.nw | cycle | RedfishDiscovery.nvswitch_power | 拒绝 | POST, curl, jq |

## oem/smc

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| add_user.sh | 工具 | nodeos HOSTS bmc adduser · bmc_user_cli.py | 差异 | POST, curl, jq |
| ins-saa.sh | 工具 | SAA 安装 | 缺口 | curl |
| nodebios.smc | pending | nodebios pending | 待验证 | PATCH, curl, ipmitool, jq |
| nodebios.smc | pct | PCT 操作说明 | 缺口 | PATCH, curl, ipmitool, jq |
| nodebios.smc | 查询 | nodebios · subjects/bios.py → SmcRedfish.bios | 待验证 | PATCH, curl, ipmitool, jq |
| nodebios.smc | base | nodebios · subjects/bios.py → SmcRedfish.bios | 差异 | PATCH, curl, ipmitool, jq |
| nodebios.smc | opt | nodebios opt → SmcRedfish.bios_opt | 差异 | PATCH, curl, ipmitool, jq |
| nodebootorder.smc | 查询 | nodebootorder · subjects/__init__.py → Oem.bootorder | 待验证 | curl, jq |
| nodeeventlog.smc | 查询 | nodeeventlog · subjects/eventlog.py → SmcRedfish.eventlog | 待验证 | POST, curl, jq |
| nodeeventlog.smc | clear | nodeeventlog · subjects/eventlog.py → SmcRedfish.eventlog | 待验证 | POST, curl, jq |
| nodefan.smc | check | nodefan check | 待验证 | PATCH, curl, ipmitool, jq |
| nodefan.smc | 查询 | nodefan · caps/fan.py | 待验证 | PATCH, curl, ipmitool, jq |
| nodefan.smc | auto | nodefan · caps/fan.py → SmcRedfish.fan_control | 待验证 | PATCH, curl, ipmitool, jq |
| nodefan.smc | max | nodefan · caps/fan.py → SmcRedfish.fan_control | 待验证 | PATCH, curl, ipmitool, jq |
| nodefru.smc | 查询 | nodefru · subjects/management.py | 待验证 | curl, jq |
| nodeinventory.smc | 查询 | nodeinventory · subjects/inventory.py → Oem.firmware_inventory | 待验证 | curl, jq |
| nodemacs.smc | 查询 | nodemacs · subjects/__init__.py → SmcRedfish.macs | 待验证 | curl, jq |
| nodemon.smc | 查询 | nodemon · caps/monitor.py | 待验证 | curl, jq |
| nodenetboot.smc | 引导 | nodenetboot · subjects/netboot.py → SmcRedfish.netboot | 差异 | PATCH, POST, curl, jq |
| nodenetboot.smc | apply | nodenetboot · subjects/netboot.py → SmcRedfish.netboot | 差异 | PATCH, POST, curl, jq |
| nodepower.smc | 查询 | nodepower · subjects/power.py · test_power_smc_status_is_normalized | 有测试 | POST, curl, jq |
| nodepower.smc | on | nodepower · subjects/power.py | 待验证 | POST, curl, jq |
| nodepower.smc | off | nodepower · subjects/power.py | 待验证 | POST, curl, jq |
| nodepower.smc | reset | nodepower · subjects/power.py | 待验证 | POST, curl, jq |
| nodepower.smc | reseat | nodepower · subjects/power.py | 待验证 | POST, curl, jq |
| nodepsu.smc | 查询 | nodepsu · caps/psu.py | 待验证 | curl, jq |
| nodetasks.smc | 查询 | nodetask · subjects/management.py | 差异 | curl, jq |
| nodeuser.smc | check | nodeos HOSTS bmc checkuser | 差异 | DELETE, POST, curl, jq |
| nodeuser.smc | 查询 | nodeos HOSTS bmc · bmc_user_cli.py | 差异 | DELETE, POST, curl, jq |
| nodeuser.smc | add | nodeos HOSTS bmc · bmc_user_cli.py | 差异 | DELETE, POST, curl, jq |
| nodeuser.smc | del | nodeos HOSTS bmc · bmc_user_cli.py | 差异 | DELETE, POST, curl, jq |
| nodevm.smc | 查询 | nodevm · subjects/vm.py → SmcRedfish.vm | 待验证 | POST, curl, jq |
| nodevm.smc | mount | nodevm · subjects/vm.py → SmcRedfish.vm | 待验证 | POST, curl, jq |
| nodevm.smc | eject | nodevm · subjects/vm.py → SmcRedfish.vm | 待验证 | POST, curl, jq |

## sol

| 旧文件 | 动作 | 新版入口及定位 | 状态 | 旧依赖标记 |
| --- | --- | --- | --- | --- |
| sol_control.py | 工具 | nodepower / nodeboot / nodeeventlog · subjects/power.py | 差异 | — |
| sol_exec.py | 工具 | SOL 批量执行，nodeconsole 仅为交互入口 | 缺口 | — |
| sol_file.py | 工具 | SOL 文件传输 | 缺口 | — |
