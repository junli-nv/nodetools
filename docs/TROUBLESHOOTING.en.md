# Field troubleshooting and recovery checks

[中文](TROUBLESHOOTING.md) · [Batch log analysis](LOG-ANALYSIS.en.md)

## Start with one affected node

Replace HGX001 with an inventory name. Run the command for the symptom from the repository root. Save the output before changing anything.

| Symptom | First check | Next step |
|---|---|---|
| Power alarm | `./nodepsu HGX001` | Record the slot, health and both wattages. Check other slots on the same feed. |
| Fan or temperature alarm | `./nodefan HGX001 check` | Count fan IDs. Compare `./nodetemp HGX001` with a peer under similar load. |
| Missing network port | `./nodemacs HGX001` | Match the slot and MAC against `./nodebootorder HGX001`. Keep disconnected ports. |
| Firmware mismatch | `./nodeinventory HGX001` | Match component and instance before comparing versions. |
| BIOS change has no effect | `./nodebios HGX001 pending` | Compare with `./nodebios HGX001` and confirm the activation window. |

## Preserve the incident record

Before clearing logs, restarting, updating or replacing parts, save targets, rack positions, model, firmware, load, time zone and capture time. Keep stdout, stderr and exit status separately. Check host, BMC and HMC clock offsets. Record actions between before and after samples. Restrict raw records and sanitize shared copies.

Find silent hosts first. Compare component IDs and counts with a known complete system of the same model, then compare readings. Report an alarm even if every node shows it. NA means unavailable. Zero is a reported value.

## SMC

Example: `5,Critical,in=0W/out=0W` identifies slot 5. If adjacent nodes on one feed show the same event, check the shared feed first. If only one slot is affected, check its power path and module status. After recovery, confirm that the slot is present, health is OK and the alarm stays clear over the observation window.

**Critical PSU with zero input and output.** Compare other slots with nodepsu. Correlate neighboring nodes by rack, feed and time with PDU records, maintenance and redundancy state. Zero watts alone cannot identify the cause. Recheck all slots, power and new events at comparable load.

**Fans and settings.** Check fan IDs with nodefan check. Separate percentages from RPM. Compare firmware by instance and keep backup versions. BIOS pending values await activation. After approved maintenance, verify active settings and one NUMA domain per socket in the OS. Verify PCT Enable under CPU P State Control against the site performance profile.

## Aivres / KAYTUS

Compare ActiveBMC, BackupBMC and individual GPUs separately. Keep BIOS group names, spaces and full values. Correlate bmc, hmc and alarm records from nodeeventlog. Match nodemacs rows to PCIe locations, slots, ports and management interfaces. Preserve down links, zero addresses and repeated rows. Verify boot ports with nodebootorder.

## Dell

If RPM looks normal but alarms persist, check ThermalSubsystem FanRedundancy, DellFanBoards Name and Status.Health, then state, PWM and RPM per fan. Use 1000 RPM for initial screening. RedundancyType under PowerSubsystem describes power supplies only. If fan evidence is missing, check the chassis resources in the appendix.

## GB200 NVL

### Compute tray events

Align BMC SEL, HMC EventLog, FPGA and power register records and NVDebug by time. Group RUN_POWER_FAULT_L and PS_RUN_PWR_FAULT under power, THERM_OVERT_INT and FPGA or PCB temperature signals under cooling, and FAN_FAIL_IN_L under fans. Keep ThrottleReason and both assertion and recovery events.

Check site power and cooling first. Follow vendor procedures within an approved maintenance window. Record host restarts separately from confirmed AC cycles. If the issue recurs after a confirmed cycle, provide both sets of evidence for vendor review of tray replacement.

### NVLink

Confirm these GB200 criteria with the site before use. Use Pre-FEC Raw BER for trends. Post-FEC Effective BER requires a site acceptance limit. Post-PLR Symbol BER must be below 1e-25 with zero SymbolErrors and zero unintended link drops. Confirm criteria for other hardware and firmware.

Keep node, timestamp, GPU, port and full MetricProperty. Match samples by port. Divide RXBytes and TXBytes deltas by elapsed seconds and 10⁹ for GB/s. Resample on stale timestamps, counter resets or missing ports. EffectiveError counts alone cannot establish BER. Correlate LinkDownedCount deltas and LinkDownReasonCode with maintenance records.

### NVSwitch and power shelves

Recheck RIP, IB_TIMEOUT, ports and events over comparable windows. After a UPHY change, read each switch back, check platform GPU reset or tray reboot requirements and verify link recovery. Check tray HSC and shelf PSUs separately. Keep unavailable output power distinct from measured input.

## Other platforms and cabling

Check both Lenovo BF3 ports and pending jobs. Distinguish Compal Web SEL, BMC and decoded logs. Separate Gigabyte B300 and GB300 records. After approved manual fan testing restore Auto per vendor procedure and verify it. Compare the LLDP local interface, neighbor and remote port with the cable plan for each fabric. Check BF3 mode, MTU and error deltas before separately authorized load tests.

## Appendix — Inspecting a saved snapshot

Set SNAPSHOT to a saved JSON or JSON.gz file and ROLE to dell or gb200. Match the node and firmware first. Check each expected port and sampling window separately. Missing evidence requires follow-up. A successful extraction alone does not establish health.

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
