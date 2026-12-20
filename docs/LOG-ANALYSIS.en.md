# Batch log analysis by vendor

[中文](LOG-ANALYSIS.md)

[SMC](#smc) · [Aivres / KAYTUS](#aivres--kaytus) · [Dell](#dell) · [Lenovo](#lenovo) · [Compal](#compal) · [Gigabyte](#gigabyte) · [AMI](#ami) · [BYD](#byd) · [DGX](#dgx) · [Netweb](#netweb) · [GB200 NVL](#gb200-nvl)

Choose a vendor and run the checks you need. Start each batch in Bash at the repository root. For saved logs, point d at the existing directory and skip collection.

```bash
set -o pipefail
umask 077
d=$(mktemp -d) || exit 1
SHELVES='smc-powershelf01'
SWITCHES='smc-nvswitch01'
NODELIST='smc-gpu[01-02]'
```

Replace the sample hosts. Separate models and roles. Check exit codes and .err files. Interpret historical thresholds in light of system load and power state.

Headings identify the old scripts. Current commands select the vendor from inventory. Archived examples expect the original columns. Check separate groups for missing rows as well as inline -C markers.

## SMC

### BIOS values and hosts by setting · `nodebios.smc`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

### Firmware by component · `nodeinventory.smc`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
for part in BIOS BMC CPLD GPU MCU NIC PCIeSwitch PowerSupply; do
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); split(s,a,/[= \t]/); if(index(a[1],p)) print}' "$d/fw" > "$d/part"
  if test -s "$d/part"; then echo "$part"; LC_ALL=C sort "$d/part" | ./nodetools bak -c; fi
done
```

### Fan health and speed · `nodefan.smc`

```bash
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
awk -F, 'NF<4 || $NF!="OK" {print; next}
{u=$(NF-1); v=(u=="RPM" || u=="%" ? $(NF-2) : u)}
v=="NA" || (u!="%" && v!~/%$/ && v+0<100)' "$d/fan"
```

Archived fan.txt

```bash
awk -F ',' '($(NF-1)<100 || $NF!="OK"){print $0}' fan.txt
```

### PSU health and output power · `nodepsu.smc`

```bash
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/psu"
```

Archived psu.txt

```bash
awk -F ',' '($NF<100 || $(NF-2)!="OK"){print $0}' psu.txt
```

### Fan and PSU IDs

Keep duplicate IDs. Check collection errors for hosts with NO_ROWS.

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

Archived SMC logs

```bash
cut -d, -f1 fan.txt | sort | ./nodetools bak -c
cut -d, -f1 psu.txt | sort | ./nodetools bak -c
```

## Aivres / KAYTUS

### BIOS settings · `nodebios.avr`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

For legacy AVR colon-delimited settings, preserve spaces in option names.

```bash
sed -E 's/^([^:]+: *[^:=]+): /\1=/' "$d/bios" | ./nodetools bak --key-value
```

### Firmware versions by changed item · `nodeinventory.avr`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
./nodetools bak -C "$d/fw" | tee "$d/fw-diff"
awk '/\[DIFF[0-9]+\]/{print $1}' "$d/fw-diff" | sort -u |
while read -r key; do
  awk -v k="$key" '{s=$0; sub(/^[^:]+: */,"",s); split(s,a,/ +/); if(a[1]==k) print}' "$d/fw" | ./nodetools bak -c
done
```

### Fan health and speed · `nodefan.avr`

```bash
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
awk -F, 'NF<4 || $NF!="OK" {print; next}
{u=$(NF-1); v=(u=="RPM" || u=="%" ? $(NF-2) : u)}
v=="NA" || (u!="%" && v!~/%$/ && v+0<100)' "$d/fan"
```

Archived fan.txt

```bash
awk -F ',' '($(NF-1)<100 || $NF!="OK"){print $0}' fan.txt
```

### PSU health and output power · `nodepsu.avr`

```bash
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/psu"
```

Archived psu.txt

```bash
awk -F ',' '($NF<100 || $(NF-2)!="OK"){print $0}' psu.txt
```

## Dell

### BIOS settings and warnings · `nodebios.dell`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios-raw"
grep '=' "$d/bios-raw" | LC_ALL=C sort > "$d/bios"
grep -v '=' "$d/bios-raw"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

### Group by FQDD or component prefix · `nodeinventory.dell`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
awk '{s=$0; sub(/^[^:]+: */,"",s); sub(/^FQDD=/,"",s); sub(/[._ =].*/,"",s); if(s!="") print s}' "$d/fw" |
sort -u | while read -r part; do
  echo "$part"
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); sub(/^FQDD=/,"",s); sub(/[._ =].*/,"",s); if(s==p) print}' "$d/fw" |
    LC_ALL=C sort | ./nodetools bak -c
done | tee "$d/fw-diff"
```

### Fan health and speed · `nodefan.dell`

```bash
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
awk -F, 'NF<4 || $NF!="OK" {print; next}
{u=$(NF-1); v=(u=="RPM" || u=="%" ? $(NF-2) : u)}
v=="NA" || (u!="%" && v!~/%$/ && v+0<1000)' "$d/fan"
```

### PSU health and output power · `nodepsu.dell`

```bash
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/psu"
```

Archived psu.txt

```bash
awk -F ',' '($NF<100 || $(NF-1)!="OK"){print $0}' psu.txt
```

### Archived Dell fan logs

Use only with legacy fan.txt containing redundancy, cooling boards and RPM in the last column.

```bash
grep RedundancyType fan.txt | ./nodetools bak -c
grep Cooling fan.txt | grep -v ,OK
grep Fan fan.txt | awk -F ',' '($NF<1000){print $0}'
```

### Temperature and missing readings · `nodetemp.dell`

```bash
./nodetemp "$NODELIST" 2>"$d/temp.err" | tee "$d/temp"
awk -F, 'NF<4 || $(NF-1)!="OK" || $NF=="NA"' "$d/temp"
```

## Lenovo

### Compare BIOS key families · `nodebios.lenovo`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
awk '{s=$0; sub(/^[^:]+: */,"",s); sub(/[_=].*/,"",s); if(s!="") print s}' "$d/bios" |
sort -u | while read -r part; do
  echo "$part"
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); sub(/[_=].*/,"",s); if(s==p) print}' "$d/bios" |
    LC_ALL=C sort | ./nodetools bak -c
done | tee "$d/bios-diff"
```

### Firmware by site component list · `nodeinventory.lenovo`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
for part in BMC- boot_drive Bundle.Current ExpBoard HGX_FW_BMC HGX_FW_ConnectX HGX_FW_ERoT HGX_FW_FPGA HGX_FW_GPU HGX_FW_NV HGX_FW_SXM HGX_InfoROM HPM Interposer LXPM PCIeDevice PSU Retimer SCM UEFI; do
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); split(s,a,/[= \t]/); if(index(a[1],p)) print}' "$d/fw" > "$d/part"
  if test -s "$d/part"; then echo "$part"; LC_ALL=C sort "$d/part" | ./nodetools bak -c; fi
done
```

## Compal

### BIOS groups · `nodebios.cpl`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

### Firmware differences · `nodeinventory.cpl`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
./nodetools bak -C "$d/fw" | tee "$d/fw-diff"
```

### Fan health and speed · `nodefan.cpl`

```bash
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
awk -F, 'NF<4 || $NF!="OK" {print; next}
{u=$(NF-1); v=(u=="RPM" || u=="%" ? $(NF-2) : u)}
v=="NA" || (u!="%" && v!~/%$/ && v+0<100)' "$d/fan"
```

Archived fan.txt

```bash
awk -F ',' '($(NF-1)<100 || $NF!="OK"){print $0}' fan.txt
```

### PSU health and output power · `nodepsu.cpl`

```bash
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/psu"
```

Archived psu.txt

```bash
awk -F ',' '($NF<100 || $(NF-1)!="OK"){print $0}' psu.txt
```

## Gigabyte

### BIOS groups · `nodebios.giga`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

### Firmware differences · `nodeinventory.giga`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
./nodetools bak -C "$d/fw" | tee "$d/fw-diff"
```

## AMI

### BIOS groups · `nodebios.ami`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -c "$d/bios" | grep -v '='
```

### Firmware differences · `nodeinventory.ami`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
grep -w null "$d/fw"
grep -v -w null "$d/fw" | ./nodetools bak -c
```

## BYD

### BIOS groups · `nodebios.byd`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -c "$d/bios" | grep -v '='
```

### Firmware differences · `nodeinventory.byd`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
grep -w null "$d/fw"
grep -v -w null "$d/fw" | ./nodetools bak -c
```

## DGX

### BIOS groups · `nodebios.dgx`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -c "$d/bios" | grep -v '='
```

### Firmware differences · `nodeinventory.dgx`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
grep -w null "$d/fw"
grep -v -w null "$d/fw" | ./nodetools bak -c
```

## Netweb

### BIOS groups · `nodebios.nw`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -c "$d/bios" | grep -v '='
```

### Firmware differences · `nodeinventory.nw`

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
grep -w null "$d/fw"
grep -v -w null "$d/fw" | ./nodetools bak -c
```

### Critical PSU alerts · `nodepsu.nw`

```bash
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
grep -i Critical "$d/psu"
```

## GB200 NVL

### Compute tray BIOS · `nodebios`

```bash
./nodebios "$NODELIST" 2>"$d/bios.err" | tee "$d/bios"
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```

### Compute tray firmware · `nodeinventory`

Strip the trailing instance number only from the grouping key.

```bash
./nodeinventory "$NODELIST" 2>"$d/fw.err" | tee "$d/fw"
awk '{s=$0; sub(/^[^:]+: */,"",s); sub(/[ =].*/,"",s); sub(/_[0-9]+$/,"",s); if(s!="") print s}' "$d/fw" |
sort -u | while read -r part; do
  echo "$part"
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); sub(/[ =].*/,"",s); sub(/_[0-9]+$/,"",s); if(s==p) print}' "$d/fw" |
    LC_ALL=C sort | ./nodetools bak -c
done | tee "$d/fw-diff"
```

### Compute tray fans · `nodefan`

```bash
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
grep -v ',OK$' "$d/fan"
```

### Compute tray fault signals · `nodeeventlog`

```bash
./nodeeventlog "$NODELIST" hmc 2>"$d/hmc.err" | tee "$d/hmc"
./nodeeventlog "$NODELIST" bmc 2>"$d/bmc.err" | tee "$d/bmc"
cat "$d/hmc" "$d/bmc" > "$d/events"
grep -o 'property.*detected' "$d/events" | sort | uniq -c
for key in THERM_OVERT_INT TEMP_ALERT_INT ThrottleReason SEC_FPGA_THERM_OVERT_L FPGA_THERM_OVERT_L RUN_POWER_FAULT_L PS_RUN_PWR_FAULT FAN_FAIL_IN_L PCB_TEMP_ALERT-I; do
grep -Fw "$key" "$d/events"
done
```

### Switch tray critical events · `nvsweventlog`

```bash
./nvsweventlog "$SWITCHES" 2>"$d/switch.err" | tee "$d/switch"
grep -i Critical "$d/switch"
```

### Switch tray error counters · `nvswhc`

```bash
./nvswhc "$SWITCHES" --check logs,rip --since 24h 2>"$d/hc.err" | tee "$d/hc"
grep -E '(^|,)(RIP|IB_TIMEOUT|HealthNG):([1-9][0-9]*|NA)(,|$)|: (ERROR|UNKNOWN)' "$d/hc"
```

### Power shelf modules · `pspsu`

List input-only readings separately. Output power is unknown.

```bash
./pspsu "$SHELVES" 2>"$d/shelf.err" | tee "$d/shelf"
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/shelf"
```

Archived pspsu logs

```bash
awk -F ',' '($NF<100 || $(NF-2)!="OK"){print $0}' psu.txt
```
