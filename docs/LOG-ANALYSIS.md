# 批量日志分析
[English](LOG-ANALYSIS.en.md)

## 采集与比较

在仓库根目录用 Bash 执行。按机型、角色和运行状态分批。每批使用独立目录，保留原始文件和标准错误。核对退出码及预期节点，完全无输出的节点无法从日志推断。
```bash
set -o pipefail
umask 077
d=$(mktemp -d) || exit 1
SHELVES='smc-powershelf01'
SWITCHES='smc-nvswitch01'
NODELIST='smc-gpu[01-02]'
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
```

`bak -c` 合并相同输出。单独用 `-C` 时，行数相同、与组首平均字符相似度至少 50% 的输出归入首个匹配组，按行标记变化，随后与最大组作整行对比。原始行序影响结果。缺行或差异大时会分组，单看标记会漏项。

## BIOS

```bash
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```
按键比较可忽略顺序，显示缺项和各取值的节点。仅对确认是设置的行转换 Aivres 旧式冒号分隔，保留空格。Dell 混合日志先检查警告。Lenovo 可按下划线前缀分组。AMI、BYD、DGX、Netweb 可用 -c 查看整组。

旧版 Aivres 日志仅将已确认的配置行存入 bios-colon，单独转换。
```bash
sed -E 's/^([^:]+: *[^:=]+): /\1=/' "$d/bios-colon" | ./nodetools bak --key-value
```

## 固件版本

先比较全部记录。SMC 按部件拆分，Dell、Lenovo 和 GB200 按名称前缀选取，保留实例编号。Aivres 的 ActiveBMC 与 BackupBMC 分开比较。按现场名称补充分组。缺少整个类别的节点只在全量比较中可见。
```bash
LC_ALL=C sort "$d/fw" | ./nodetools bak -C
for part in BIOS BMC CPLD GPU MCU NIC PCIeSwitch PowerSupply boot_drive Bundle.Current ExpBoard HGX_FW_ConnectX HGX_FW_ERoT HGX_FW_FPGA HGX_FW_NV HGX_FW_SXM HGX_InfoROM HPM Interposer LXPM PCIeDevice PSU Retimer SCM UEFI; do
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); split(s,a,/[= \t]/); if(index(a[1],p)) print}' "$d/fw" > "$d/part"
  if test -s "$d/part"; then echo "$part"; LC_ALL=C sort "$d/part" | ./nodetools bak -c; fi
done
```
同键多值用 -c 保留。AMI、BYD、DGX、Netweb 旧流程会排除 null，先检查缺读再用 `grep -v -w null`。

## 风扇与供电

```bash
./nodelist "$NODELIST" --long | cut -d: -f1 | LC_ALL=C sort -u > "$d/expected"
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
```
SMC、Aivres、Compal 历史筛查线为 100 RPM，Dell 用 1000。GB200 只查健康时设为 0。Dell 旧日志另查 RedundancyType 和 Cooling，新版普通风扇行无法证明冗余。
```bash
awk -F, -v limit=100 '
NF<4 {print "CHECK",$0; next}
$NF!="OK" {print "STATUS",$0; next}
{
  unit=$(NF-1)
  v=(unit=="RPM" || unit=="%" ? $(NF-2) : unit)
  if (unit=="%" || v~/%$/) {
    sub(/%$/, "", v)
    if (v!~/^[0-9]+$/ || v+0>100) print "CHECK",$0
  } else if (v!~/^[0-9]+$/) print "CHECK",$0
  else if (v+0<limit) print "LOW",$0
}' "$d/fan"
for file in "$d/fan" "$d/psu"; do
  echo "$file"
  awk -F, 'NF>=3 && $1~/^[^:]+: *[^ ]/ && $1!~/: *ERROR/ {print $1}' "$file" |
    LC_ALL=C sort > "$d/ids"
  cut -d: -f1 "$d/ids" | LC_ALL=C sort -u > "$d/seen"
  if test -s "$d/expected"; then
    LC_ALL=C comm -23 "$d/expected" "$d/seen" | sed 's/^/NO_ROWS /'
  else
    echo "CHECK inventory" >&2
  fi
  if test -s "$d/ids"; then ./nodetools bak -c "$d/ids"; fi
done
```
NO_ROWS 表示没有部件记录，先核对采集错误。百分比读数不套用 RPM 阈值。
比较编号时保留重复记录。结合清单核对整机无响应和所有节点共同缺失的部件。

SMC、Aivres、Dell、Compal 和电源架的历史筛查线为 100 W。以下只筛输出功率。低负载和待机也可能低于阈值，需对照设备状态。Netweb 可直接查 Critical。
```bash
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/psu"
```

NVL 计算托盘的 HSC 是托盘遥测。检查物理电源时另存电源架记录，替换上面命令的文件名。LiteOn 仅报告输入时保留该值。
```bash
./pspsu "$SHELVES" 2>"$d/shelf.err" | tee "$d/shelf"
```

## GB200 事件与 NVSwitch

先设置 SHELVES 和 SWITCHES 为各角色清单范围。核查事件时间、设备与原始上下文，分别检查 BMC、HMC 记录。
```bash
./nodeeventlog "$NODELIST" hmc 2>"$d/hmc.err" | tee "$d/hmc"
./nodeeventlog "$NODELIST" bmc 2>"$d/bmc.err" | tee "$d/bmc"
cat "$d/hmc" "$d/bmc" > "$d/events"
./nvsweventlog "$SWITCHES" 2>"$d/switch.err" | tee "$d/switch"
./nvswhc "$SWITCHES" --check logs,rip --since 24h 2>"$d/hc.err" | tee "$d/hc"
```
```bash
grep -o 'property.*detected' "$d/events" | sort | uniq -c
for key in THERM_OVERT_INT TEMP_ALERT_INT ThrottleReason SEC_FPGA_THERM_OVERT_L FPGA_THERM_OVERT_L RUN_POWER_FAULT_L PS_RUN_PWR_FAULT FAN_FAIL_IN_L PCB_TEMP_ALERT-I; do
  grep -Fw "$key" "$d/events"
done
grep -i Critical "$d/switch"
grep -E '(^|,)(RIP|IB_TIMEOUT|HealthNG):([1-9][0-9]*|NA)(,|$)|: (ERROR|UNKNOWN)' "$d/hc"
```

## 温度与采集失败

按默认温度行的末两列检查健康与缺读。逐个检查错误文件。grep 返回 1 只表示无匹配。
```bash
./nodetemp "$NODELIST" 2>"$d/temp.err" | tee "$d/temp"
```
```bash
awk -F, 'NF<4 || $(NF-1)!="OK" || $NF=="NA"' "$d/temp"
grep -H . "$d"/*.err
grep -H -E ': *ERROR([: ]|$)' "$d"/{bios,fw,fan,psu,temp}
```
