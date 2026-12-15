# Dell PowerEdge XE9780 旧脚本对照

样本为 B300、Xeon 6767P、iDRAC 1.30.60.52、BIOS 1.9.16。表中命令省略主机名。读数、预览和写入分别验收。

| 旧脚本 | 入口 | 本轮核对结果与边界 |
|---|---|---|
| ins-racadm.sh | `scripts/ins-racadm.sh --check` | 管理端 11.4.0.0 预检通过。Ubuntu 24.04 amd64 可用 `--install [ARCHIVE]`，新装未实测 |
| nodebf3.dell | `nodebios NODE bf3-status` | 实测两个端口配置为 NIC。旧脚本的模式写入、建任务和开机未执行。其他平台的 `bf3` 可能写 BIOS |
| nodebios.dell | `nodebios`、`pending`、`base`、`opt --dry-run` | 查询和预览实测。base 只关 SNC 和 CPU 虚拟化，opt 增加 PerfOptimized。暂存仅模拟，未验证激活、OS 拓扑和性能 |
| nodebootorder.dell | `nodebootorder` | 两种布局均有启动顺序回放 |
| nodeeventlog.dell | `nodeeventlog` | 实机读取 SEL，清空未验证 |
| nodefan.dell | `nodefan`、`check`、`max`、`auto` | 两台验证 Max 和 Off，仅调偏移，保留排风上限和 ThermalProfile |
| nodefru.dell | `nodefru` | 两种布局有回放，归档已脱敏 |
| nodeinventory.dell | `nodeinventory`、`nodefw NODE show` | 对比 Redfish 固件集合，未逐行比对 racadm swinventory |
| nodeipmi.dell | `nodebmc NODE ipmi` | 之前在一台启用并验证，保留原权限，不强制 PrivLimit 4 |
| nodemacs.dell | `nodemacs` | 两种布局均回放 4 个以太网地址 |
| nodemon.dell | `nodemon`、`--psu-mode`、`trace`、`history`、`average` | 保留 GPU_W。trace 实测每台 127 条。history 返回温度统计，不自动导出 CSV。average 依赖 OME-PMP，现场样本未发现报告 |
| nodenetboot.dell | `nodenetboot` | 只读列表有回放。旧固定槽位设置与电源动作未验收，勿以 net 动作试探 |
| nodepsu.dell | `nodepsu`、`--details`、`mode`、`rs` | rs 为 mode 别名。max 关闭冗余，nm 为 PSU 冗余，failover 为 A/B 电网冗余。三者默认预览，单节点加 `--apply` 才写入，写入仅模拟 |
| nodetemp.dell | `nodetemp`、`nodeinlet` | 进出风和 CPU 温度有回放 |
| nodeuser.dell | `nodeos NODE bmc listuser` | 账号管理走 OS 入口。没有自动把固定槽位 9 提升为管理员 |
| nodevm.dell | `nodevm`、`lic`、`enable`、`mount`、`umount` | 状态有回放，未执行许可变更或挂载 |

## 注意事项

安装包来自 [Dell 2FGYM](https://www.dell.com/support/home/en-us/drivers/driversdetails?driverid=2fgym)。检查通过时跳过安装。在线安装依赖 curl，离线安装使用同版本原包。两者均校验 SHA-256。现场 racadm 返回证书告警，应核实管理网络的信任配置。

`nodebios NODE bf3-status` 显示配置值。Disabled 对应 NIC，Enabled 对应 DPU。实际生效需另核实，参见 [NVIDIA BlueField 文档](https://docs.nvidia.com/networking/display/nvidia-bluefield-bsp-v4-13-2-2025-lts-u2.pdf#page=227)。

PSU_MODE 来自 ServerPwr.1.PSRedPolicy，PSU_HEALTH 和 PSU_STATE 来自 PowerSupplyRedundancy。10 节点带策略查询用时 7.14 秒。已知机型时汇总 4 次 GET，开启选项后 6 次。其他厂商尚无同等策略认证。

两种布局都能读取主机电源状态。仅主机布局未暴露 HGX 管理器，GPU_W 返回 NA。两台散热偏移均为 Off。历史电源告警与 HGX 缺失的因果关系未证实。

## 已确认型号的节点组

可在已核实为相同型号的组中设置下列变量。不要对异构 compute 组统一指定型号。

```ini
[xe9780:vars]
platform=hgx
oem=dell
generation=b300
role=compute
system_model=PowerEdge XE9780
```

组中还需列出实际节点。两台样本的 nodemacs 对比中，GET 从 6 次降至 1 次，耗时分别由 7.57 秒降至 2.92 秒、1.21 秒降至 0.36 秒，四行输出完全一致。现场 inventory.ini 未调整。
