# Batch log analysis by vendor

[中文](LOG-ANALYSIS.md)

Run Bash at the repository root. Set NODELIST to hosts of one model. Skip collection for saved logs. Archive previous files before tee overwrites them.

```bash
set -o pipefail
umask 077
NODELIST='HGX[001-008]'
```

Check collection errors and host counts first. Review the full `-C` output for missing or reordered rows. Interpret low power readings in light of system load.

Compare against the original target list. Run this example on fan.txt or replace it with the log under review. NO_ROWS includes failed and silent hosts. Check stderr separately. See [troubleshooting](TROUBLESHOOTING.en.md).

```bash
./nodelist "$NODELIST" --long | cut -d: -f1 | LC_ALL=C sort -u > expected.txt
awk -F: '/^[^:]+:/ && !/: *ERROR([ :]|$)/ && $0 !~ /: *$/ {print $1}' fan.txt |
    LC_ALL=C sort -u > seen.txt
LC_ALL=C comm -23 expected.txt seen.txt | sed 's/^/NO_ROWS /'
```

## SMC

### nodebios

Look up each changed setting in the original log and group hosts by value.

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

Also compare by key. Different row counts can hide changes from the DIFF loop. Check `<missing>` and the hosts excluded from comparison.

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

Compare only like models. NO_ROWS means the host reported other items but omitted this family. Check silent hosts and errors separately.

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

Also compare by key. Different row counts can hide changes from the DIFF loop. Check `<missing>` and the hosts excluded from comparison.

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

Compare only like models. NO_ROWS means the host reported other items but omitted this family. Check silent hosts and errors separately.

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

Also compare by key. Different row counts can hide changes from the DIFF loop. Check `<missing>` and the hosts excluded from comparison.

```bash
./nodetools bak --key-value bios.txt
```

### nodefan

```bash
./nodefan "$NODELIST" check | tee fan.txt

awk -F, 'NF<4 || $NF!="OK" || $(NF-1)=="NA" ||
    ($(NF-1)!~/%$/ && $(NF-1)+0<1000)' fan.txt
```

Use these two checks only for logs with redundancy and cooling board rows.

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

Compare only like models. NO_ROWS means the host reported other items but omitted this family. Check silent hosts and errors separately.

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

Also compare by key. Different row counts can hide changes from the DIFF loop. Check `<missing>` and the hosts excluded from comparison.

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

Also compare by key. Different row counts can hide changes from the DIFF loop. Check `<missing>` and the hosts excluded from comparison.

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

Use NODELIST for compute trays, SWITCHES for switch trays and SHELVES for power shelves.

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

Also compare by key. Different row counts can hide changes from the DIFF loop. Check `<missing>` and the hosts excluded from comparison.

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

NO_OUTPUT_READING indicates unavailable output power.

```bash
./pspsu "$SHELVES" | tee psu.txt

awk -F, '
    NF!=3 || $2!="OK" {print; next}
    $3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING", $0; next}
    {w=$3; sub(/^.*out=/,"",w); if(w+0<100) print}
' psu.txt
```
