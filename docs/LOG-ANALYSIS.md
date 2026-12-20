# 按厂商分析批量日志

[English](LOG-ANALYSIS.en.md)

[SMC](#smc) · [Aivres / KAYTUS](#aivres--kaytus) · [Dell](#dell) · [Lenovo](#lenovo) · [Compal](#compal) · [Gigabyte](#gigabyte) · [AMI](#ami) · [BYD](#byd) · [DGX](#dgx) · [Netweb](#netweb) · [GB200 NVL](#gb200-nvl)

选择厂商后，按需执行该节命令。每批在仓库根目录用 Bash 设置目标和日志目录。已有日志可直接指定 d，跳过采集。

```bash
set -o pipefail
umask 077
d=$(mktemp -d) || exit 1
SHELVES='smc-powershelf01'
SWITCHES='smc-nvswitch01'
NODELIST='smc-gpu[01-02]'
```

替换示例节点。按机型和角色分批，核对退出码和 .err 文件。历史阈值用于初筛，低负载时结合运行状态判断。

各节标注旧脚本名。当前命令使用清单选择厂商。旧版文件示例沿用原列序。-C 标出组内差异，缺行时还要检查分组。

## SMC

### 按 BIOS 选项列出不同取值及节点 · `nodebios.smc`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

### 按八类部件比较固件 · `nodeinventory.smc`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
for part in BIOS BMC CPLD GPU MCU NIC PCIeSwitch PowerSupply; do
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); split(s,a,/[= \t]/); if(index(a[1],p)) print}' "$d/fw" > "$d/part"
  if test -s "$d/part"; then echo "$part"; LC_ALL=C sort "$d/part" | ./nodetools bak -c; fi
done
```

### 风扇健康与转速 · `nodefan.smc`

```bash
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
awk -F, 'NF<4 || $NF!="OK" {print; next}
{u=$(NF-1); v=(u=="RPM" || u=="%" ? $(NF-2) : u)}
v=="NA" || (u!="%" && v!~/%$/ && v+0<100)' "$d/fan"
```

旧版 fan.txt

```bash
awk -F ',' '($(NF-1)<100 || $NF!="OK"){print $0}' fan.txt
```

### 电源健康与输出功率 · `nodepsu.smc`

```bash
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/psu"
```

旧版 psu.txt

```bash
awk -F ',' '($NF<100 || $(NF-2)!="OK"){print $0}' psu.txt
```

### 核对风扇和电源编号

保留重复编号。NO_ROWS 表示该节点没有部件记录，先查采集错误。

```bash
./nodelist "$NODELIST" --long | cut -d: -f1 | LC_ALL=C sort -u > "$d/expected"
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

旧版 SMC 日志

```bash
cut -d, -f1 fan.txt | sort | ./nodetools bak -c
cut -d, -f1 psu.txt | sort | ./nodetools bak -c
```

## Aivres / KAYTUS

### BIOS 选项 · `nodebios.avr`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

旧版 AVR 的冒号格式用下列命令，保留选项名中的空格。

```bash
sed -E 's/^([^:]+: *[^:=]+): /\1=/' "$d/bios" | ./nodetools bak --key-value
```

### 逐项查看有差异的固件 · `nodeinventory.avr`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
./nodetools bak -C "$d/fw" | tee "$d/fw-diff"
awk '/\[DIFF[0-9]+\]/{print $1}' "$d/fw-diff" | sort -u |
while read -r key; do
  awk -v k="$key" '{s=$0; sub(/^[^:]+: */,"",s); split(s,a,/ +/); if(a[1]==k) print}' "$d/fw" | ./nodetools bak -c
done
```

### 风扇健康与转速 · `nodefan.avr`

```bash
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
awk -F, 'NF<4 || $NF!="OK" {print; next}
{u=$(NF-1); v=(u=="RPM" || u=="%" ? $(NF-2) : u)}
v=="NA" || (u!="%" && v!~/%$/ && v+0<100)' "$d/fan"
```

旧版 fan.txt

```bash
awk -F ',' '($(NF-1)<100 || $NF!="OK"){print $0}' fan.txt
```

### 电源健康与输出功率 · `nodepsu.avr`

```bash
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/psu"
```

旧版 psu.txt

```bash
awk -F ',' '($NF<100 || $(NF-2)!="OK"){print $0}' psu.txt
```

## Dell

### 分离 BIOS 设置与警告 · `nodebios.dell`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios-raw"
grep '=' "$d/bios-raw" | LC_ALL=C sort > "$d/bios"
grep -v '=' "$d/bios-raw"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

### 按 FQDD 或部件名前缀归类 · `nodeinventory.dell`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
awk '{s=$0; sub(/^[^:]+: */,"",s); sub(/^FQDD=/,"",s); sub(/[._ =].*/,"",s); if(s!="") print s}' "$d/fw" |
sort -u | while read -r part; do
  echo "$part"
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); sub(/^FQDD=/,"",s); sub(/[._ =].*/,"",s); if(s==p) print}' "$d/fw" |
    LC_ALL=C sort | ./nodetools bak -c
done | tee "$d/fw-diff"
```

### 风扇健康与转速 · `nodefan.dell`

```bash
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
awk -F, 'NF<4 || $NF!="OK" {print; next}
{u=$(NF-1); v=(u=="RPM" || u=="%" ? $(NF-2) : u)}
v=="NA" || (u!="%" && v!~/%$/ && v+0<1000)' "$d/fan"
```

### 电源健康与输出功率 · `nodepsu.dell`

```bash
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/psu"
```

旧版 psu.txt

```bash
awk -F ',' '($NF<100 || $(NF-1)!="OK"){print $0}' psu.txt
```

### 旧版 Dell 风扇日志

仅适用于含冗余、冷却板及末列 RPM 的旧 fan.txt。

```bash
grep RedundancyType fan.txt | ./nodetools bak -c
grep Cooling fan.txt | grep -v ,OK
grep Fan fan.txt | awk -F ',' '($NF<1000){print $0}'
```

### 温度和缺读 · `nodetemp.dell`

```bash
./nodetemp "$NODELIST" 2>"$d/temp.err" | tee "$d/temp"
awk -F, 'NF<4 || $(NF-1)!="OK" || $NF=="NA"' "$d/temp"
```

## Lenovo

### 按首个下划线前的名称比较 · `nodebios.lenovo`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
awk '{s=$0; sub(/^[^:]+: */,"",s); sub(/[_=].*/,"",s); if(s!="") print s}' "$d/bios" |
sort -u | while read -r part; do
  echo "$part"
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); sub(/[_=].*/,"",s); if(s==p) print}' "$d/bios" |
    LC_ALL=C sort | ./nodetools bak -c
done | tee "$d/bios-diff"
```

### 按现场部件清单比较版本 · `nodeinventory.lenovo`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
for part in BMC- boot_drive Bundle.Current ExpBoard HGX_FW_BMC HGX_FW_ConnectX HGX_FW_ERoT HGX_FW_FPGA HGX_FW_GPU HGX_FW_NV HGX_FW_SXM HGX_InfoROM HPM Interposer LXPM PCIeDevice PSU Retimer SCM UEFI; do
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); split(s,a,/[= \t]/); if(index(a[1],p)) print}' "$d/fw" > "$d/part"
  if test -s "$d/part"; then echo "$part"; LC_ALL=C sort "$d/part" | ./nodetools bak -c; fi
done
```

## Compal

### BIOS 配置分组 · `nodebios.cpl`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

### 固件差异 · `nodeinventory.cpl`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
./nodetools bak -C "$d/fw" | tee "$d/fw-diff"
```

### 风扇健康与转速 · `nodefan.cpl`

```bash
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
awk -F, 'NF<4 || $NF!="OK" {print; next}
{u=$(NF-1); v=(u=="RPM" || u=="%" ? $(NF-2) : u)}
v=="NA" || (u!="%" && v!~/%$/ && v+0<100)' "$d/fan"
```

旧版 fan.txt

```bash
awk -F ',' '($(NF-1)<100 || $NF!="OK"){print $0}' fan.txt
```

### 电源健康与输出功率 · `nodepsu.cpl`

```bash
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/psu"
```

旧版 psu.txt

```bash
awk -F ',' '($NF<100 || $(NF-1)!="OK"){print $0}' psu.txt
```

## Gigabyte

### BIOS 配置分组 · `nodebios.giga`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

### 固件差异 · `nodeinventory.giga`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
./nodetools bak -C "$d/fw" | tee "$d/fw-diff"
```

## AMI

### BIOS 配置分组 · `nodebios.ami`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -c "$d/bios" | grep -v '='
```

### 固件差异 · `nodeinventory.ami`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
grep -w null "$d/fw"
grep -v -w null "$d/fw" | ./nodetools bak -c
```

## BYD

### BIOS 配置分组 · `nodebios.byd`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -c "$d/bios" | grep -v '='
```

### 固件差异 · `nodeinventory.byd`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
grep -w null "$d/fw"
grep -v -w null "$d/fw" | ./nodetools bak -c
```

## DGX

### BIOS 配置分组 · `nodebios.dgx`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -c "$d/bios" | grep -v '='
```

### 固件差异 · `nodeinventory.dgx`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
grep -w null "$d/fw"
grep -v -w null "$d/fw" | ./nodetools bak -c
```

## Netweb

### BIOS 配置分组 · `nodebios.nw`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -c "$d/bios" | grep -v '='
```

### 固件差异 · `nodeinventory.nw`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
grep -w null "$d/fw"
grep -v -w null "$d/fw" | ./nodetools bak -c
```

### 电源严重告警 · `nodepsu.nw`

```bash
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
grep -i Critical "$d/psu"
```

## GB200 NVL

### 计算托盘 BIOS · `nodebios`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

### 计算托盘固件 · `nodeinventory`

只在分组时去掉末尾实例编号，保留原始记录。

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
awk '{s=$0; sub(/^[^:]+: */,"",s); sub(/[ =].*/,"",s); sub(/_[0-9]+$/,"",s); if(s!="") print s}' "$d/fw" |
sort -u | while read -r part; do
  echo "$part"
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); sub(/[ =].*/,"",s); sub(/_[0-9]+$/,"",s); if(s==p) print}' "$d/fw" |
    LC_ALL=C sort | ./nodetools bak -c
done | tee "$d/fw-diff"
```

### 计算托盘风扇 · `nodefan`

```bash
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
grep -v ',OK$' "$d/fan"
```

### 计算托盘故障信号 · `nodeeventlog`

```bash
./nodeeventlog "$NODELIST" hmc 2>"$d/hmc.err" | tee "$d/hmc"
./nodeeventlog "$NODELIST" bmc 2>"$d/bmc.err" | tee "$d/bmc"
cat "$d/hmc" "$d/bmc" > "$d/events"
grep -o 'property.*detected' "$d/events" | sort | uniq -c
for key in THERM_OVERT_INT TEMP_ALERT_INT ThrottleReason SEC_FPGA_THERM_OVERT_L FPGA_THERM_OVERT_L RUN_POWER_FAULT_L PS_RUN_PWR_FAULT FAN_FAIL_IN_L PCB_TEMP_ALERT-I; do
grep -Fw "$key" "$d/events"
done
```

### 交换托盘严重告警 · `nvsweventlog`

```bash
./nvsweventlog "$SWITCHES" 2>"$d/switch.err" | tee "$d/switch"
grep -i Critical "$d/switch"
```

### 交换托盘异常计数 · `nvswhc`

```bash
./nvswhc "$SWITCHES" --check logs,rip --since 24h 2>"$d/hc.err" | tee "$d/hc"
grep -E '(^|,)(RIP|IB_TIMEOUT|HealthNG):([1-9][0-9]*|NA)(,|$)|: (ERROR|UNKNOWN)' "$d/hc"
```

### 电源架模块 · `pspsu`

只有输入功率时单列，输出功率未知。

```bash
./pspsu "$SHELVES" 2>"$d/shelf.err" | tee "$d/shelf"
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/shelf"
```

旧版 pspsu 日志

```bash
awk -F ',' '($NF<100 || $(NF-2)!="OK"){print $0}' psu.txt
```
