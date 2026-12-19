# Batch log analysis
[中文](LOG-ANALYSIS.md)

## Capture and comparison

Run Bash from the repository root. Separate models, roles and power states. Use a fresh directory per batch and retain stdout and stderr. Check exit codes and expected hosts. A silent host leaves no record for bak.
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

`bak -c` groups identical output. Standalone `-C` uses the first equal-length group with a mean line quick ratio of at least 50% against its first member. Inline markers precede the full comparison against the largest group. Order matters. Missing rows or dissimilar text may form separate groups without markers.

## BIOS

```bash
./nodetools bak -C "$d/bios" | tee "$d/diff"
grep -E '\[DIFF[0-9]+\]' "$d/diff" | cut -d= -f1
grep -E '^[^:]+: *(ERROR|[^:=]+=)' "$d/bios" | ./nodetools bak --key-value
```
Field comparison ignores order and shows missing keys and hosts per value. Convert legacy Aivres colon separators only on confirmed settings. Preserve spaces. Inspect Dell warnings separately. Group Lenovo keys by underscore prefix. Use -c for AMI, BYD, DGX and Netweb.

For archived Aivres settings only, put confirmed setting rows in bios-colon.
```bash
sed -E 's/^([^:]+: *[^:=]+): /\1=/' "$d/bios-colon" | ./nodetools bak --key-value
```

## Firmware versions

Compare the full inventory first. Select SMC components and Dell, Lenovo or GB200 families by name. Keep instance IDs and separate Aivres ActiveBMC and BackupBMC. Adjust names to the log. A missing family can disappear from filtered results.
```bash
LC_ALL=C sort "$d/fw" | ./nodetools bak -C
for part in BIOS BMC CPLD GPU MCU NIC PCIeSwitch PowerSupply boot_drive Bundle.Current ExpBoard HGX_FW_ConnectX HGX_FW_ERoT HGX_FW_FPGA HGX_FW_NV HGX_FW_SXM HGX_InfoROM HPM Interposer LXPM PCIeDevice PSU Retimer SCM UEFI; do
  awk -v p="$part" '{s=$0; sub(/^[^:]+: */,"",s); split(s,a,/[= \t]/); if(index(a[1],p)) print}' "$d/fw" > "$d/part"
  if test -s "$d/part"; then echo "$part"; LC_ALL=C sort "$d/part" | ./nodetools bak -c; fi
done
```
Use -c for repeated keys. Legacy AMI, BYD, DGX and Netweb workflows excluded null. Review missing readings before using `grep -v -w null`.

## Fans and power

```bash
./nodelist "$NODELIST" --long | cut -d: -f1 | LC_ALL=C sort -u > "$d/expected"
./nodefan "$NODELIST" check 2>"$d/fan.err" | tee "$d/fan"
./nodepsu "$NODELIST" 2>"$d/psu.err" | tee "$d/psu"
```
Historical RPM screens use 100 for SMC, Aivres and Compal, 1000 for Dell and 0 for GB200 health checks. Inspect RedundancyType and Cooling in legacy Dell logs. Current fan rows alone cannot establish redundancy.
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
NO_ROWS means no component rows. Check errors before inferring missing hardware. RPM limits exclude percentage readings.
Keep duplicate IDs. Check expected hosts and hardware counts separately for silent nodes and fleet-wide omissions.

The historical SMC, Aivres, Dell, Compal and shelf screen used 100 W. Here it applies to output only. Check standby and load before diagnosing low power. For Netweb, search for Critical.
```bash
awk -F, 'NF!=3 {print "CHECK",$0;next}
$2!="OK" {print "STATUS",$0;next}
$3!~/(^|\/)out=[0-9]+([.][0-9]+)?W$/ {print "NO_OUTPUT_READING",$0;next}
{w=$3; sub(/^.*out=/,"",w); if(w+0<100) print "LOW",$0}' "$d/psu"
```

NVL compute HSC readings describe the tray. Run the same screen on the shelf file for physical supplies. Keep the input reading when LiteOn reports input only.
```bash
./pspsu "$SHELVES" 2>"$d/shelf.err" | tee "$d/shelf"
```

## GB200 events and NVSwitch

Set SHELVES and SWITCHES to the respective inventory ranges before collection. Check timestamps and device context in the original BMC and HMC logs.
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

## Temperature and collection failures

Check health and missing readings in the final two temperature columns. Review each error file. A grep exit code of 1 means no match.
```bash
./nodetemp "$NODELIST" 2>"$d/temp.err" | tee "$d/temp"
```
```bash
awk -F, 'NF<4 || $(NF-1)!="OK" || $NF=="NA"' "$d/temp"
grep -H . "$d"/*.err
grep -H -E ': *ERROR([: ]|$)' "$d"/{bios,fw,fan,psu,temp}
```
