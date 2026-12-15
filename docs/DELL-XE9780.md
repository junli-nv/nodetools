# Dell PowerEdge XE9780 旧脚本对照

样本为 B300、Xeon 6767P、iDRAC 1.30.60.52、BIOS 1.9.16。表中命令省略主机名。读数、预览和写入分别验收。

| 旧脚本 | 入口 | 本轮核对结果与边界 |
|---|---|---|
| ins-racadm.sh | `scripts/ins-racadm.sh --check` | 管理端 11.4.0.0 预检通过。Ubuntu 24.04 amd64 可用 `--install [ARCHIVE]`，新装未实测 |
| nodebf3.dell | `nodebios NODE bf3-status` | 实测两个端口配置为 NIC。旧脚本的模式写入、建任务和开机未执行。其他平台的 `bf3` 可能写 BIOS |
| nodebios.dell | `nodebios`、`pending`、`base`、`opt --dry-run` | 查询和预览实测。base 只关 SNC 和 CPU 虚拟化，opt 增加 PerfOptimized。暂存仅模拟，未验证激活、OS 拓扑和性能 |
| nodebootorder.dell | `nodebootorder` | 标准样本回放 3 个启动项 |
| nodeeventlog.dell | `nodeeventlog` | 实机读取 SEL，清空未验证 |
| nodefan.dell | `nodefan`、`check`、`max`、`auto` | 两台验证 Max 和 Off，仅调偏移，保留排风上限和 ThermalProfile |
| nodefru.dell | `nodefru` | 标准样本已脱敏并回放 |
| nodeinventory.dell | `nodeinventory`、`nodefw NODE show` | 对比 Redfish 固件集合，未逐行比对 racadm swinventory |
| nodeipmi.dell | `nodebmc NODE ipmi` | 之前在一台启用并验证，保留原权限，不强制 PrivLimit 4 |
| nodemacs.dell | `nodemacs` | 回放 4 个以太网地址 |
| nodemon.dell | `nodemon`、`--psu-mode`、`trace`、`history`、`average` | 保留 GPU_W。trace 实测每台 127 条。history 返回温度统计，不自动导出 CSV。average 依赖 OME-PMP，现场样本未发现报告 |
| nodenetboot.dell | `nodenetboot` | 旧 mac 动作的 Id、MACAddress 和 UefiDevicePath 由 nodemacs 提供。只读列表有回放。已删除旧固定槽位 net 分支及关联电源动作 |
| nodepsu.dell | `nodepsu`、`--details`、`mode`、`rs` | rs 为 mode 别名。max 关闭冗余，nm 为 PSU 冗余，failover 为 A/B 电网冗余。三者默认预览，单节点加 `--apply` 才写入，写入仅模拟 |
| nodetemp.dell | `nodetemp`、`nodeinlet` | 进出风和 CPU 温度有回放 |
| nodeuser.dell | `nodeos NODE bmc listuser` | 账号管理走 OS 入口。没有自动把固定槽位 9 提升为管理员 |
| nodevm.dell | `nodevm`、`lic`、`enable`、`mount`、`umount` | 状态有回放，未执行许可变更或挂载 |

## 注意事项

安装包来自 [Dell 2FGYM](https://www.dell.com/support/home/en-us/drivers/driversdetails?driverid=2fgym)。检查通过时跳过安装。在线安装依赖 curl，离线安装使用同版本原包。两者均校验 SHA-256。现场 racadm 返回证书告警，应核实管理网络的信任配置。

`nodebios NODE bf3-status` 显示配置值。Disabled 对应 NIC，Enabled 对应 DPU。实际生效需另核实，参见 [NVIDIA BlueField 文档](https://docs.nvidia.com/networking/display/nvidia-bluefield-bsp-v4-13-2-2025-lts-u2.pdf#page=227)。

PSU_MODE 来自 ServerPwr.1.PSRedPolicy，PSU_HEALTH 和 PSU_STATE 来自 PowerSupplyRedundancy。10 节点带策略查询用时 7.14 秒。已知机型时汇总 4 次 GET，开启选项后 6 次。其他厂商尚无同等策略认证。

标准快照包含主机和 HGX 资源。缺少 GPU 功耗时 GPU_W 返回 NA，该场景由离线测试模拟。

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

## 串口验收

`nodeconsole` 属于必验项 CAP-CONSOLE。实测 IPMI SOL 建连成功，单次回车后 15 秒未见登录提示。Ctrl-] 退出码 0，SOL 占用位图 0000 → 0100 → 0000，已确认释放。主机串口输出仍待验证。整机认证待完成。仅有 SSH 登录、SOL 配置或模拟测试均不足以通过。

## 现场复核

BIOS SerialComm=Off、SerialPortAddress=Com1、FailSafeBaud=115200。核对 Linux /proc/tty/driver/serial、/proc/consoles 和 serial-getty 的实际映射。仅凭 COM 名称不能确认 SOL 路由。

未配置机型时，XE9780 识别由 5 次 GET 降至 3 次，显式资源选择优先。实测 nodemacs、nodefan、nodetemp、nodeeventlog 各 4 次，nodemon 7 次，带 PSU 策略 9 次。固件展开 85 项耗时 35.5 秒，保留并发分项读取。双系统只读查询区分主机和 HGX，写入仍使用原校验。
