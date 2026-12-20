# 按厂商分析批量日志

[English](LOG-ANALYSIS.en.md)

在仓库根目录用 Bash 执行。将 NODELIST 设为同一机型的节点范围。已有日志可跳过采集。每批先保存上次的文件，tee 会覆盖同名文件。

```bash
set -o pipefail
umask 077
NODELIST='HGX[001-008]'
```

先核对采集错误和节点数。`-C` 标记组内差异，行数或顺序不同还要查看完整分组。低功率阈值用于初筛，结合负载判断。

按采集时的目标清单检查漏报。以下以 fan.txt 为例，其他日志可替换文件名。NO_ROWS 包括只返回错误和完全无响应的节点，结合标准错误区分。见[现场排障](TROUBLESHOOTING.md)。

```bash
./nodelist "$NODELIST" --long | cut -d: -f1 | LC_ALL=C sort -u > expected.txt
awk -F: '/^[^:]+:/ && !/: *ERROR([ :]|$)/ && $0 !~ /: *$/ {print $1}' fan.txt |
    LC_ALL=C sort -u > seen.txt
LC_ALL=C comm -23 expected.txt seen.txt | sed 's/^/NO_ROWS /'
```

## SMC

### nodebios

按差异项回查原始日志，列出每个取值对应的节点。

```bash
./nodebios "$NODELIST" | tee bios.txt

./nodetools bak -C bios.txt |
    grep -E '\[DIFF[0-9]+\]' | cut -d'=' -f1 | sort -u |
while IFS= read -r key; do
    echo "============= $key ============="
    awk -v k="$key" '{s=$0; sub(/^[^:]+: */,"",s)}
        index(s,k "=")==1' bios.txt | ./nodetools bak -c
done
```

再按键核对。节点行数不同时，上面的循环可能没有输出。检查 `<missing>` 和未参与比较的节点。

```bash
./nodetools bak --key-value bios.txt
```

### nodefan

```bash
./nodefan "$NODELIST" check | tee fan.txt

awk -F, 'NF<4 || $NF!="OK" || $(NF-1)=="NA" ||
    ($(NF-1)!~/%$/ && $(NF-1)+0<100)' fan.txt

cut -d, -f1 fan.txt | sort | ./nodetools bak -c
```

### nodeinventory

同型机之间按部件比较。NO_ROWS 表示该节点返回了其他记录，却没有这一类部件。完全无响应和采集错误按本页开头的方法检查。

```bash
./nodeinventory "$NODELIST" | tee fw.txt

for part in BIOS BMC CPLD GPU MCU NIC PCIeSwitch PowerSupply; do
    echo "============= $part ============="
    awk -v p="$part" '
        /^[^:]+: *ERROR([ :]|$)/ {next}
        /^[^:]+: *[^ ]/ {
            host=$0; sub(/:.*/, "", host); hosts[host]=1
            sub(/^[^:]+: */, "")
            if (index($1,p)) {print host ": " $0; found[host]=1}
        }
        END {if (length(found)) for (h in hosts) if (!(h in found)) print h ": NO_ROWS " p}
    ' fw.txt > part.txt
    if test -s part.txt; then
        LC_ALL=C sort part.txt | ./nodetools bak -c
    else
        echo "NO_ROWS $part"
    fi
done
```

### nodepsu

```bash
./nodepsu "$NODELIST" | tee psu.txt

awk -F, '
    NF!=3 || $2!="OK" {print; next}
    $3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING", $0; next}
    {w=$3; sub(/^.*out=/,"",w); if(w+0<100) print}
' psu.txt

cut -d, -f1 psu.txt | sort | ./nodetools bak -c
```

## Aivres / KAYTUS

### nodebios

```bash
./nodebios "$NODELIST" | tee bios.txt

./nodetools bak -C bios.txt |
    grep -E '\[DIFF[0-9]+\]' | cut -d':' -f1 | sort -u |
while IFS= read -r key; do
    echo "============= $key ============="
    awk -v k="$key" '{s=$0; sub(/^[^:]+: */,"",s)}
        index(s,k ":")==1' bios.txt | ./nodetools bak -c
done
```

再按键核对。节点行数不同时，上面的循环可能没有输出。检查 `<missing>` 和未参与比较的节点。

```bash
sed -E 's/^([^:]+: *[^:]+): /\1=/' bios.txt | ./nodetools bak --key-value
```

### nodefan

```bash
./nodefan "$NODELIST" check | tee fan.txt

awk -F, 'NF<4 || $NF!="OK" || $(NF-1)=="NA" ||
    ($(NF-1)!~/%$/ && $(NF-1)+0<100)' fan.txt
```

### nodeinventory

同型机之间按部件比较。NO_ROWS 表示该节点返回了其他记录，却没有这一类部件。完全无响应和采集错误按本页开头的方法检查。

```bash
./nodeinventory "$NODELIST" | tee fw.txt

LC_ALL=C sort fw.txt > fw-sorted.txt
awk '/^[^:]+:/ && !/: *ERROR([ :]|$)/ {sub(/^[^:]+: */, ""); if (NF) print $1}' fw-sorted.txt |
    sort -u |
while IFS= read -r part; do
    awk -v p="$part" '
        /^[^:]+: *ERROR([ :]|$)/ {next}
        /^[^:]+: *[^ ]/ {
            h=$0; sub(/:.*/, "", h); hosts[h]=1
            sub(/^[^:]+: */, "")
            if ($1==p) {rows[h]=rows[h] h ": " $0 "\n"; values[h]=values[h] $0 "\n"}
        }
        END {
            for (h in hosts) {
                if (!(h in rows)) rows[h]=h ": NO_ROWS " p "\n"
                variants[values[h]]=1
            }
            if (length(variants)>1) for (h in hosts) printf "%s",rows[h]
        }
    ' fw-sorted.txt > part.txt
    if test -s part.txt; then
        echo "============= $part ============="
        ./nodetools bak -c part.txt
    fi
done
```

### nodepsu

```bash
./nodepsu "$NODELIST" | tee psu.txt

awk -F, '
    NF!=3 || $2!="OK" {print; next}
    $3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING", $0; next}
    {w=$3; sub(/^.*out=/,"",w); if(w+0<100) print}
' psu.txt
```

## Dell

### nodebios

```bash
./nodebios "$NODELIST" | tee bios-raw.txt

grep '=' bios-raw.txt | LC_ALL=C sort > bios.txt
./nodetools bak -C bios.txt |
    grep -E '\[DIFF[0-9]+\]' | cut -d'=' -f1 | sort -u |
while IFS= read -r key; do
    echo "============= $key ============="
    awk -v k="$key" '{s=$0; sub(/^[^:]+: */,"",s)}
        index(s,k "=")==1' bios.txt | ./nodetools bak -c
done
```

再按键核对。节点行数不同时，上面的循环可能没有输出。检查 `<missing>` 和未参与比较的节点。

```bash
./nodetools bak --key-value bios.txt
```

### nodefan

```bash
./nodefan "$NODELIST" check | tee fan.txt

awk -F, 'NF<4 || $NF!="OK" || $(NF-1)=="NA" ||
    ($(NF-1)!~/%$/ && $(NF-1)+0<1000)' fan.txt
```

以下两条只用于含冗余和冷却板记录的日志。

```bash
grep RedundancyType fan.txt | ./nodetools bak -c
grep Cooling fan.txt | grep -v ',OK'
```

### nodeinventory

```bash
./nodeinventory "$NODELIST" | tee fw.txt

awk '{sub(/^[^:]+: */,""); key=$1; sub(/[._].*/,"",key); print key}' fw.txt |
    sort -u |
while IFS= read -r part; do
    echo "============= $part ============="
    awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); split(s,a); key=a[1]; sub(/[._].*/,"",key); if(key==p) print}' fw.txt |
        LC_ALL=C sort | ./nodetools bak -c
done | tee fw-diff.txt
```

### nodepsu

```bash
./nodepsu "$NODELIST" | tee psu.txt

awk -F, '
    NF!=3 || $2!="OK" {print; next}
    $3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING", $0; next}
    {w=$3; sub(/^.*out=/,"",w); if(w+0<100) print}
' psu.txt
```

### nodetemp

```bash
./nodetemp "$NODELIST" | tee temp.txt

awk -F, 'NF<4 || $(NF-1)!="OK" || $NF=="NA"' temp.txt
```

## Lenovo

### nodebios

```bash
./nodebios "$NODELIST" | tee bios.txt

awk '{sub(/^[^:]+: */,""); key=$1; sub(/[_=].*/,"",key); print key}' bios.txt |
    sort -u |
while IFS= read -r part; do
    echo "============= $part ============="
    awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); split(s,a); key=a[1]; sub(/[_=].*/,"",key); if(key==p) print}' bios.txt |
        LC_ALL=C sort | ./nodetools bak -c
done | tee bios-diff.txt
```

### nodeinventory

同型机之间按部件比较。NO_ROWS 表示该节点返回了其他记录，却没有这一类部件。完全无响应和采集错误按本页开头的方法检查。

```bash
./nodeinventory "$NODELIST" | tee fw.txt

for part in BMC- boot_drive Bundle.Current ExpBoard HGX_FW_BMC HGX_FW_ConnectX HGX_FW_ERoT HGX_FW_FPGA HGX_FW_GPU HGX_FW_NV HGX_FW_SXM HGX_InfoROM HPM Interposer LXPM PCIeDevice PSU Retimer SCM UEFI; do
    echo "============= $part ============="
    awk -v p="$part" '
        /^[^:]+: *ERROR([ :]|$)/ {next}
        /^[^:]+: *[^ ]/ {
            host=$0; sub(/:.*/, "", host); hosts[host]=1
            sub(/^[^:]+: */, "")
            if (index($1,p)) {print host ": " $0; found[host]=1}
        }
        END {if (length(found)) for (h in hosts) if (!(h in found)) print h ": NO_ROWS " p}
    ' fw.txt > part.txt
    if test -s part.txt; then
        LC_ALL=C sort part.txt | ./nodetools bak -c
    else
        echo "NO_ROWS $part"
    fi
done | tee fw-diff.txt
```

## Compal

### nodebios

```bash
./nodebios "$NODELIST" | tee bios.txt

./nodetools bak -C bios.txt |
    grep -E '\[DIFF[0-9]+\]' | cut -d'=' -f1 | sort -u |
while IFS= read -r key; do
    echo "============= $key ============="
    awk -v k="$key" '{s=$0; sub(/^[^:]+: */,"",s)}
        index(s,k "=")==1' bios.txt | ./nodetools bak -c
done
```

再按键核对。节点行数不同时，上面的循环可能没有输出。检查 `<missing>` 和未参与比较的节点。

```bash
./nodetools bak --key-value bios.txt
```

### nodefan

```bash
./nodefan "$NODELIST" check | tee fan.txt

awk -F, 'NF<4 || $NF!="OK" || $(NF-1)=="NA" ||
    ($(NF-1)!~/%$/ && $(NF-1)+0<100)' fan.txt
```

### nodeinventory

```bash
./nodeinventory "$NODELIST" | tee fw.txt

./nodetools bak -C fw.txt | tee fw-diff.txt
```

### nodepsu

```bash
./nodepsu "$NODELIST" | tee psu.txt

awk -F, '
    NF!=3 || $2!="OK" {print; next}
    $3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING", $0; next}
    {w=$3; sub(/^.*out=/,"",w); if(w+0<100) print}
' psu.txt
```

## Gigabyte

### nodebios

```bash
./nodebios "$NODELIST" | tee bios.txt

./nodetools bak -C bios.txt |
    grep -E '\[DIFF[0-9]+\]' | cut -d'=' -f1 | sort -u |
while IFS= read -r key; do
    echo "============= $key ============="
    awk -v k="$key" '{s=$0; sub(/^[^:]+: */,"",s)}
        index(s,k "=")==1' bios.txt | ./nodetools bak -c
done
```

再按键核对。节点行数不同时，上面的循环可能没有输出。检查 `<missing>` 和未参与比较的节点。

```bash
./nodetools bak --key-value bios.txt
```

### nodeinventory

```bash
./nodeinventory "$NODELIST" | tee fw.txt

./nodetools bak -C fw.txt | tee fw-diff.txt
```

## AMI

### nodebios

```bash
./nodebios "$NODELIST" | tee bios.txt

./nodetools bak -c bios.txt | grep -v '='
```

### nodeinventory

```bash
./nodeinventory "$NODELIST" | tee fw.txt

grep -w null fw.txt
grep -v -w null fw.txt | ./nodetools bak -c
```

## BYD

### nodebios

```bash
./nodebios "$NODELIST" | tee bios.txt

./nodetools bak -c bios.txt | grep -v '='
```

### nodeinventory

```bash
./nodeinventory "$NODELIST" | tee fw.txt

grep -w null fw.txt
grep -v -w null fw.txt | ./nodetools bak -c
```

## DGX

### nodebios

```bash
./nodebios "$NODELIST" | tee bios.txt

./nodetools bak -c bios.txt | grep -v '='
```

### nodeinventory

```bash
./nodeinventory "$NODELIST" | tee fw.txt

grep -w null fw.txt
grep -v -w null fw.txt | ./nodetools bak -c
```

## Netweb

### nodebios

```bash
./nodebios "$NODELIST" | tee bios.txt

./nodetools bak -c bios.txt | grep -v '='
```

### nodeinventory

```bash
./nodeinventory "$NODELIST" | tee fw.txt

grep -w null fw.txt
grep -v -w null fw.txt | ./nodetools bak -c
```

### nodepsu

```bash
./nodepsu "$NODELIST" | tee psu.txt

grep -i Critical psu.txt
```

## GB200 NVL

NODELIST 选择计算托盘，SWITCHES 选择交换托盘，SHELVES 选择电源架。

### nodebios

```bash
./nodebios "$NODELIST" | tee bios.txt

./nodetools bak -C bios.txt |
    grep -E '\[DIFF[0-9]+\]' | cut -d'=' -f1 | sort -u |
while IFS= read -r key; do
    echo "============= $key ============="
    awk -v k="$key" '{s=$0; sub(/^[^:]+: */,"",s)}
        index(s,k "=")==1' bios.txt | ./nodetools bak -c
done
```

再按键核对。节点行数不同时，上面的循环可能没有输出。检查 `<missing>` 和未参与比较的节点。

```bash
./nodetools bak --key-value bios.txt
```

### nodeeventlog

```bash
./nodeeventlog "$NODELIST" bmc | tee bmc.txt
./nodeeventlog "$NODELIST" hmc | tee hmc.txt
cat bmc.txt hmc.txt > events.txt

grep -o 'property.*detected' events.txt | sort -u
for key in THERM_OVERT_INT TEMP_ALERT_INT ThrottleReason SEC_FPGA_THERM_OVERT_L FPGA_THERM_OVERT_L RUN_POWER_FAULT_L PS_RUN_PWR_FAULT FAN_FAIL_IN_L PCB_TEMP_ALERT-I; do
    echo "============= $key ============="
    grep -Fw "$key" events.txt
done
```

### nodefan

```bash
./nodefan "$NODELIST" check | tee fan.txt

grep -v ',OK$' fan.txt
```

### nodeinventory

```bash
./nodeinventory "$NODELIST" | tee fw.txt

awk '{sub(/^[^:]+: */,""); key=$1; sub(/_[0-9]+$/,"",key); print key}' fw.txt |
    sort -u |
while IFS= read -r part; do
    echo "============= $part ============="
    awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); split(s,a); key=a[1]; sub(/_[0-9]+$/,"",key); if(key==p) print}' fw.txt |
        LC_ALL=C sort | ./nodetools bak -c
done | tee fw-diff.txt
```

### nvsweventlog

```bash
./nvsweventlog "$SWITCHES" | tee switch.txt

grep -i Critical switch.txt
```

### nvswhc

```bash
./nvswhc "$SWITCHES" --check logs,rip --since 24h | tee hc.txt

grep -E '(^|,)(RIP|IB_TIMEOUT):([1-9][0-9]*|NA)(,|$)|: (ERROR|UNKNOWN)' hc.txt
```

### pspsu

NO_OUTPUT_READING 表示缺少输出功率读数。

```bash
./pspsu "$SHELVES" | tee psu.txt

awk -F, '
    NF!=3 || $2!="OK" {print; next}
    $3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING", $0; next}
    {w=$3; sub(/^.*out=/,"",w); if(w+0<100) print}
' psu.txt
```
