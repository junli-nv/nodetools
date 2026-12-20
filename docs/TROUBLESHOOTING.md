# 现场排障与恢复验证

[English](TROUBLESHOOTING.en.md) · [批量日志分析](LOG-ANALYSIS.md)

## 从一台异常节点开始

在仓库根目录执行与现象对应的命令。将 HGX001 换成清单中的节点名，先保存输出再做变更。

| 现象 | 第一步 | 接下来查什么 |
|---|---|---|
| 电源告警 | `./nodepsu HGX001` | 记下槽位、健康状态和输入输出瓦数，核对同一支路其他槽位。 |
| 风扇或温度告警 | `./nodefan HGX001 check` | 核对风扇编号和数量，用 `./nodetemp HGX001` 对照相近负载的同型机。 |
| 找不到网口 | `./nodemacs HGX001` | 按槽位和 MAC 对照 `./nodebootorder HGX001`，保留断链端口。 |
| 固件版本不一致 | `./nodeinventory HGX001` | 先对齐部件名称和实例编号，再比较版本。 |
| BIOS 修改未生效 | `./nodebios HGX001 pending` | 对照 `./nodebios HGX001` 的当前值，确认生效时间。 |

## 先保留故障现场

清日志、重启、升级或更换部件前，保存目标清单、节点与机柜位置、型号、固件、负载、时区和采集时间。分别保存标准输出、错误和退出码。核对主机、BMC 和 HMC 时钟偏差。保留前后两个采样窗口，记录期间发生的操作。原始资料受限保存，共享前脱敏。

先找无响应节点，再核对部件编号及数量，最后比较同机型的读数。全批同一告警仍需报告。NA 表示缺读，0 是读数。每批对照已知正常机型，防止全批少报同一部件。

## SMC

例如 `5,Critical,in=0W/out=0W` 指向 5 号槽位。若同一供电支路的多台节点同时告警，优先查共用供电。只有一个槽位告警时，先核对该槽位的供电路径和模块状态。恢复后确认槽位仍可见、健康状态为 OK，观察期内无新增同类告警。

**电源为 Critical 且输入输出为零。** 用 nodepsu 核对同机其他槽位，再按机柜、供电支路及时间对齐相邻节点事件。核对 PDU 记录、维护时间和冗余状态。单条 0 W 不能定位故障。恢复后在相似负载下复查全部槽位、功率和新增告警。

**风扇和配置。** nodefan check 核对编号，百分比和 RPM 分开看。固件按部件和实例比较，保留备用版本。BIOS 的 pending 表示待生效。经授权维护后回读活动设置并在操作系统核对每插槽一个 NUMA 域。需要核对 PCT 时，在 CPU P State Control 中查看 PCT Enable，按现场性能配置核对取值。

## Aivres / KAYTUS

分开比较 ActiveBMC、BackupBMC 和各 GPU 实例。保留 BIOS 分组名、带空格的选项及完整取值。核对 nodeeventlog 的 bmc、hmc、alarm 三类记录。用 nodemacs 对照 PCIe 位置、槽位、端口及管理接口，保留断链、零地址和重复行，结合 nodebootorder 核对启动端口。

## Dell

风扇转速正常仍有告警时，分三步检查。核对 ThermalSubsystem 的 FanRedundancy，再看 DellFanBoards 的 Name、Status.Health，最后按风扇核对状态、PWM 和 RPM。先用 1000 RPM 初筛。PowerSubsystem 下的 RedundancyType 只描述电源。缺少风扇冗余信息时，按附录核对机箱资源。

## GB200 NVL

### 计算托盘事件

按时间对齐 BMC SEL、HMC EventLog、FPGA 和供电寄存器记录及 NVDebug。RUN_POWER_FAULT_L 和 PS_RUN_PWR_FAULT 查供电，THERM_OVERT_INT、FPGA 或 PCB 温度信号查冷却，FAN_FAIL_IN_L 查风扇。保留 ThrottleReason、触发及恢复事件。

先排查供电和冷却基础设施。仅在批准的维护窗口按厂商流程复测。系统重启与交流断电分开记录。若故障在确认的断电恢复后仍可复现，带齐前后证据交厂商评估托盘更换。

### NVLink

先确认现场采用以下 GB200 验收条件。Pre-FEC Raw BER 用于观察趋势。Post-FEC Effective BER 用于验收，数值上限查现场验收规范。Post-PLR Symbol BER 要求小于 1e-25，SymbolErrors 和非预期断链次数要求为 0。新机型或固件需重新确认判据。

保留节点、时间、GPU、端口和完整 MetricProperty。两次采样按同一端口配对，RXBytes、TXBytes 的差值除以实际间隔秒数和 10⁹ 得到 GB/s。时间未推进、计数回退或端口缺样时重新采样。EffectiveError 计数不能直接当 BER。对照 LinkDownedCount 增量、LinkDownReasonCode 和维护记录判断是否意外。

### NVSwitch 与电源架

按相同窗口复核 RIP、IB_TIMEOUT、端口和交换机事件。UPHY 变更后逐台回读，核对平台是否要求 GPU 重置或计算托盘重启，再检查链路恢复。托盘 HSC 与电源架 PSU 分别核对。输入功率不能代替缺失的输出功率。

## 其他平台与布线

Lenovo 核对两侧 BF3 端口和暂存作业。Compal 区分 Web SEL、BMC 和解码日志。Gigabyte B300 与 GB300 分开记录，手动风扇试验结束后按厂商流程恢复 Auto 并回读。所有平台按 LLDP 的本机接口、邻居和远端端口对照布线表，区分南北向和东西向。先核对 BF3 模式、MTU 和错误增量。压力测试另行授权。

## 附录：离线检查设备快照

将 SNAPSHOT 设为已保存的 JSON 或 JSON.gz 文件，ROLE 设为 dell 或 gb200。先核对机型与固件，再逐端口、逐采样窗口检查。缺读应列入待复核项。提取成功只说明读到了字段。

```bash
python3 - "$SNAPSHOT" "$ROLE" <<'PYTHON'
import gzip, json, sys
path, role = sys.argv[1:]
with (gzip.open if path.endswith(".gz") else open)(path, "rt") as stream:
    resources = json.load(stream)["resources"]
def body(uri):
    row = resources.get(uri, {})
    if row.get("status") != 200 or not isinstance(row.get("body"), dict):
        sys.exit("MISSING " + uri)
    return row["body"]
if role == "dell":
    root = "/redfish/v1/Chassis/System.Embedded.1/ThermalSubsystem"
    fans = body(root).get("FanRedundancy")
    print("FanRedundancy", fans or "NA")
    uri = root + "/Oem/Dell/DellFanBoards"
    boards = body(uri)
    members = boards.get("Members", [])
    if boards.get("Members@odata.nextLink") or len(members) != boards.get("Members@odata.count", len(members)):
        sys.exit("INCOMPLETE " + uri)
    for row in members:
        if "Status" not in row:
            row = body(row["@odata.id"])
        print(row.get("Name", "NA"), (row.get("Status") or {}).get("Health", "NA"))
    if not fans or not members:
        sys.exit("INCOMPLETE fan evidence")
elif role == "gb200":
    report = body("/redfish/v1/TelemetryService/MetricReports/HGX_ProcessorPortMetrics_0")
    keys = {"LinkDownedCount","LinkDownReasonCode","EffectiveError","SymbolErrors","RXBytes","TXBytes"}
    seen = {}
    for row in report.get("MetricValues") or []:
        prop = row.get("MetricProperty") or ""
        port, _, key = prop.rpartition("/")
        if key in keys:
            seen.setdefault(port, set())
            value = row.get("MetricValue")
            print(row.get("Timestamp") or report.get("Timestamp") or "NA", prop,
                  "NA" if value is None else value, sep="\t")
            if value is not None and str(value).strip().lower() not in ("", "na", "null"):
                seen[port].add(key)
    if not seen:
        sys.exit("MISSING port metrics")
    missing = [port + " " + ", ".join(sorted(keys - fields))
               for port, fields in sorted(seen.items()) if keys - fields]
    if missing:
        sys.exit("MISSING " + "\nMISSING ".join(missing))
else:
    sys.exit("ROLE=dell or gb200")
PYTHON
```
