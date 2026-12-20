# Batch log analysis by vendor

[中文](LOG-ANALYSIS.md)

These examples reproduce the original OEM scripts’ log analysis commands. Only `./python3-hostlist/pshbak -C` changes to `./nodetools bak -C`. The original script names, column positions and `dshbak -c` remain in place.

Compal calls `nodeinventory.giga`. Dell writes `bios-raw.txt` but later reads `bios.txt`. The GB200 inventory example removes `/tmp/nodeinventory.log` at the end.

## SMC

### `nodebios.smc`

```bash
./nodebios.smc $NODELIST | tee bios.txt
for i in $(cat bios.txt | ./nodetools bak -C|grep DIFF|cut -d'=' -f1); do echo -e "\n=============${i}=============";cat bios.txt | grep ${i}. | dshbak -c; done
```

### `nodefan.smc`

```bash
./nodefan.smc $NODELIST check|tee fan.txt
awk -F ',' '($(NF-1)<100 || $NF!="OK"){print $0}' fan.txt
cat fan.txt | cut -f1 -d','|sort|dshbak -c
```

### `nodeinventory.smc`

```bash
./nodeinventory.smc $NODELIST | tee log.txt
for i in BIOS BMC CPLD  GPU MCU NIC PCIeSwitch PowerSupply; do echo -e "\n=============${i}============="; grep ${i} log.txt|dshbak -c; done
```

### `nodepsu.smc`

```bash
./nodepsu.smc $NODELIST|tee psu.txt
awk -F ',' '($NF<100 || $(NF-2)!="OK"){print $0}' psu.txt
cat psu.txt|cut -f1 -d','|sort|dshbak -c
```

## Aivres / KAYTUS

### `nodebios.avr`

```bash
./nodebios.avr $NODELIST | tee bios.txt
cat bios.txt | ./nodetools bak -C | tee bios-diff.txt
for i in $(grep DIFF bios-diff.txt | cut -d':' -f1 | tr ' ' '_'); do echo -e "\n=============${i}=============";cat bios.txt | tr ' ' '_' | grep ${i}. | dshbak -c; done
```

### `nodefan.avr`

```bash
./nodefan.avr $NODELIST check|tee fan.txt
awk -F ',' '($(NF-1)<100 || $NF!="OK"){print $0}' fan.txt
```

### `nodeinventory.avr`

```bash
./nodeinventory.avr $NODELIST | tee fw.txt
for i in $(cat fw.txt|./nodetools bak -C |grep DIFF|awk '{print $1}'); do echo -e "\n=============${i}============="; cat fw.txt | grep -w ${i} | dshbak -c; done|less
```

### `nodepsu.avr`

```bash
./nodepsu.avr $NODELIST|tee psu.txt
awk -F ',' '($NF<100 || $(NF-2)!="OK"){print $0}' psu.txt
```

## Dell

### `nodebios.dell`

```bash
./nodebios.dell $NODELIST 2>&1 | tee bios-raw.txt
cat bios-raw.txt | grep '=' | sort | ./nodetools bak -C | tee bios-diff.txt
for i in $(grep DIFF bios-diff.txt | cut -d'=' -f1); do echo -e "\n=============${i}=============";cat bios.txt | grep ${i}. | dshbak -c; done
```

### `nodefan.dell`

```bash
./nodefan.dell $NODELIST check | tee fan.txt
grep RedundancyType fan.txt | dshbak -c; grep Cooling fan.txt | grep -v ,OK; grep Fan fan.txt | awk -F ',' '($NF<1000){print $0}'
```

### `nodeinventory.dell`

```bash
./nodeinventory.dell $NODELIST | tee fw.txt
for i in $(cat fw.txt| cut -f2 -d'='|tr '_' '.'|cut -f1 -d'.' |sort|uniq|sort); do echo -e "\n=============${i}=============";cat fw.txt | grep ${i}. | dshbak -c; done | tee fw-diff.txt
```

### `nodepsu.dell`

```bash
./nodepsu.dell $NODELIST | tee psu.txt
awk -F ',' '($NF<100 || $(NF-1)!="OK"){print $0}' psu.txt
```

### `nodetemp.dell`

```bash
./nodetemp.dell $NODELIST
```

## Lenovo

### `nodebios.lenovo`

```bash
./nodebios.lenovo $NODELIST 2>&1 | tee bios_tmp.txt
for i in $(cat bios_tmp.txt | cut -f2- -d':'|cut -f1 -d'_'|sort -u|paste -s -d ' '|tr -s ' '); do echo -e "\n=============${i}=============";cat bios_tmp.txt | grep ${i}. | dshbak -c; done | tee bios-diff.txt
```

### `nodeinventory.lenovo`

```bash
./nodeinventory.lenovo $NODELIST | tee fw.txt
a=($(cat fw.txt| grep -v -e Drive_ | awk '{print $2}' | tr '-' '_'|cut -d'_' -f1|tr -d '[0-9]'|sort|uniq|sort))
a=( BMC- boot_drive Bundle.Current ExpBoard HGX_FW_BMC HGX_FW_ConnectX HGX_FW_ERoT HGX_FW_FPGA HGX_FW_GPU HGX_FW_NV HGX_FW_SXM HGX_InfoROM HPM Interposer LXPM PCIeDevice PSU Retimer SCM UEFI )
for i in ${a[@]}; do echo -e "\n=============${i}=============";cat fw.txt | grep ${i}. | dshbak -c; done | tee fw-diff.txt
```

## Compal

### `nodebios.cpl`

```bash
./nodebios.cpl $NODELIST | tee bios.txt
cat bios.txt | ./nodetools bak -C | tee bios-diff.txt
for i in $(grep DIFF bios-diff.txt | cut -d'=' -f1); do echo -e "\n=============${i}=============";cat bios.txt | grep ${i}. | dshbak -c; done
```

### `nodefan.cpl`

```bash
./nodefan.cpl $NODELIST|tee fan.txt
awk -F ',' '($(NF-1)<100 || $NF!="OK"){print $0}' fan.txt
```

### `nodeinventory.cpl`

```bash
./nodeinventory.giga $NODELIST | tee fw.txt
cat fw.txt | ./nodetools bak -C | tee fw-diff.txt
```

### `nodepsu.cpl`

```bash
./nodepsu.cpl $NODELIST|tee psu.txt
awk -F ',' '($NF<100 || $(NF-1)!="OK"){print $0}' psu.txt
```

## Gigabyte

### `nodebios.giga`

```bash
./nodebios.giga $NODELIST | tee bios.txt
cat bios.txt | ./nodetools bak -C | tee bios-diff.txt
for i in $(grep DIFF bios-diff.txt | cut -d'=' -f1); do echo -e "\n=============${i}=============";cat bios.txt | grep ${i}. | dshbak -c; done
```

### `nodeinventory.giga`

```bash
./nodeinventory.giga $NODELIST | tee fw.txt
cat fw.txt | ./nodetools bak -C | tee fw-diff.txt
```

## AMI

### `nodebios.ami`

```bash
./nodebios.ami $NODELIST | dshbak -c | grep -v '='
```

### `nodeinventory.ami`

```bash
./nodeinventory.ami $NODELIST | grep -v null | dshbak -c
```

## BYD

### `nodebios.byd`

```bash
./nodebios.byd $NODELIST | dshbak -c | grep -v '='
```

### `nodeinventory.byd`

```bash
./nodeinventory.byd $NODELIST | grep -v null | dshbak -c
```

## DGX

### `nodebios.dgx`

```bash
./nodebios.dgx $NODELIST | dshbak -c | grep -v '='
```

### `nodeinventory.dgx`

```bash
./nodeinventory.dgx $NODELIST | grep -v null | dshbak -c
```

## Netweb

### `nodebios.nw`

```bash
./nodebios.nw $NODELIST | dshbak -c | grep -v '='
```

### `nodeinventory.nw`

```bash
./nodeinventory.nw $NODELIST | grep -v null | dshbak -c
```

### `nodepsu.nw`

```bash
./nodepsu.nw $NODELIST | tee psu.txt
grep -i Critical psu.txt
```

## GB200 NVL

### `nodebios`

```bash
./nodebios $NODELIST 2>&1 | tee bios.txt
cat bios.txt | ./nodetools bak -C | tee bios-diff.txt
for i in $(grep DIFF bios-diff.txt | cut -d'=' -f1); do echo -e "\n=============${i}=============";cat bios.txt | grep ${i}. | dshbak -c; done
```

### `nodeeventlog`

```bash
./nodeeventlog $NODELIST | tee log.txt
cat log.txt | grep -o  property.*detected|sort|uniq
for i in THERM_OVERT_INT TEMP_ALERT_INT ThrottleReason SEC_FPGA_THERM_OVERT_L FPGA_THERM_OVERT_L RUN_POWER_FAULT_L PS_RUN_PWR_FAULT FAN_FAIL_IN_L PCB_TEMP_ALERT-I; do echo "==========${i}=========="; cat log.txt | grep $i; done
```

### `nodefan`

```bash
./nodefan $NODELIST | tee fan.txt
grep -v ,OK fan.txt
```

### `nodeinventory`

```bash
NODELIST=$(grep PhysicalNode hosts.list|awk '{print $2}'|paste -s -d',')
./nodeinventory ${NODELIST} | tee /tmp/nodeinventory.log
for i in $(cut -f2 -d':' /tmp/nodeinventory.log|awk '{print $1}'|sed -e 's/_[0-9]$//g'|sort|uniq); do echo -e "\n=============${i}=============";cat /tmp/nodeinventory.log | grep ${i}. | dshbak -c; done | tee fw.txt
rm -f /tmp/nodeinventory.log
```

### `nvsweventlog`

```bash
./nvsweventlog $NODELIST | tee log.txt
grep Critical log.txt
```

### `nvswhc`

```bash
./nvswhc $(grep nvsw-01 hosts.list | awk '{print $1}'|paste -s -d',') | tee log.txt
grep -v RIP:0 log.txt
grep -v IB_TIMEOUT:0 log.txt
```

### `pspsu`

```bash
./pspsu $NODELIST | tee psu.txt
awk -F ',' '($NF<100 || $(NF-2)!="OK"){print $0}' psu.txt
```
