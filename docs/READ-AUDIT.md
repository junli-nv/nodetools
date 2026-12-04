# Read audit and acceptance checkpoint

This checkpoint is not a model-complete certification. The full automated
suite passed: 430 tests. Device writes were not exercised.

## Repeatable checks

Replace DEVICE with an inventory host:

```bash
python3 -m nodetools_runtime.read_audit DEVICE --list
python3 -m nodetools_runtime.read_audit DEVICE
python3 -m nodetools_runtime.batch_audit pspsu --selector-file /path/to/selector.txt --jobs 200 --expected-readings 6 --output /tmp/psu-audit.jsonl
```

The batch audit uses the production runner, saves each completed node to a
private JSONL file and refuses to overwrite existing files. Any failed or
incomplete node makes it exit nonzero. read_ok records observed execution;
only the per-capability fixture contracts in certified-reads.json certify
exact requests and row counts. Equivalent fixture coverage for all management
cases is still pending; the audit alone is not full certification.

## Last hardware batch before this checkpoint

All runs used 200 workers, a 3-second request timeout and a 5-second node
budget. Every selected node produced a recorded outcome.

| Read | Selected | Complete | Incomplete | Failed |
| --- | ---: | ---: | ---: | ---: |
| Powershelf PSU | 290 | 283 | 4 | 3 |
| Powershelf PSU-module fans | 290 | 283 | 4 | 3 |
| Compute HSC power proxy | 200 | 198 | 0 | 2 |
| Compute fans | 200 | 198 | 0 | 2 |

Powershelf failures: two connection failures and one authentication failure.
Incomplete: one shelf reports five modules, three report empty PSU and fan
collections. Two empty shelves were checked through both published chassis
aliases: legacy Power and modern PowerSupplies returned HTTP 200 with zero
modules. The underlying cause is unresolved; missing data does not prove
physical module absence or failure. Both compute failures were connection
timeouts. Overall hardware acceptance has not passed.

NVL compute nodepsu reports two HSC power readings, not physical PSUs.
Compute fan output has eight PWM and sixteen rotor RPM readings, not
24 physical fans. Lite-On shelves report six PSU-module fans.
NVSwitch fan commands and routine fan probes are excluded. The tested N5500
uses NVOS lm5066i input telemetry; output watts are not fabricated.
Only one NVSwitch HSC sample was validated; multi-node acceptance is pending.

Normal Lite-On pspsu uses one legacy Power GET with stable slot IDs.
--details uses eight GETs to merge modern identity and legacy input power.
Site inventory, credentials, raw captures and per-node results stay private.

## Audit diagnostics and credentials

Both audit entrypoints support `-x/--debug`. Diagnostics go to stderr;
read-audit JSON, batch JSONL files and regular stdout retain their formats.
The audit tools use the normal CLI defaults from inventory, including Redfish
request/connect timeouts and per-node budgets. Explicit `--timeout` and
`--node-timeout` override the corresponding defaults; no short audit-only
request/node limits are imposed. Batch `--jobs` also inherits inventory.

```bash
python3 -m nodetools_runtime.read_audit DEVICE -x --only nodefan
python3 -m nodetools_runtime.read_audit NVSWITCH -x --only nvswpsu
python3 -m nodetools_runtime.batch_audit pspsu 'shelf[01-04]' -x --jobs 200 --expected-readings 6 --output /tmp/psu-debug.jsonl
```

For mixed Redfish/NVOS audits, `--user` and `--password-env` override only
BMC credentials. NVOS uses the configured OS credentials; `--os-user` and
`--os-password-env` provide separate optional overrides. Password-env options
take environment variable names, not expanded password values. OS passwords
are omitted from audit diagnostics. Redfish curl diagnostics include BMC
credentials for reproduction, so keep debug logs private.

Switch health/monitor wrappers and both gen_* helpers also support debug.
The credential-template generator logs only its destination and permissions,
never template contents. The BCM exporter remains optional.

Offline acceptance covers the full public help/parser catalog, actual
auxiliary execution diagnostics, separate BMC/OS credentials, inherited and
explicit timeout budgets, and unchanged structured output. These checks do
not replace hardware batch acceptance or certify additional device reads.

### 2026-12-05 当前站点 HGX B200 证据缺口

仓库认证索引无 B200 / SYS-822GS-NBRT 记录；归档只有 HGX B300 和
NVL GB300，没有 HGX B200 样例。Supermicro HGX fan/psu 的
legacy_unreviewed 项不能作为本站认证。本次尚未重新读取本站设备身份、
固件，也未完成能力或批量实机验收。本站认证与样例覆盖保持未完成。
后续先核实型号/固件范围，再逐组合采集、脱敏、校验、回放及配套验收。

### 2026-12-05 HGX B200 样例补采与全站只读核对

已补存 SYS-822GS-NBRT / BMC 01.07.07.00 两份脱敏样例：
正常开机，以及确认关机时风扇 NA/Absent、PSU 输出 0 W。
归档位于 redfish-archives/hgx/b200，配套型号清单、总索引、SHA256SUMS
与 tests/test_b200_archived_evidence.py 的生产 Runner 回放。
此前“无 B200 归档”的缺口已补；全平台认证仍未完成，不新增 verified 声明。

库存 364 台全部纳入，348 台取得上述型号与固件，16 台身份未确认。
并发 64：风扇 256 台完整、92 台 NA/Absent、16 台访问失败；
PSU 348 台各 6 模块完整，16 台访问失败（12 台 HTTP 401、4 台连接超时）。
92 台风扇缺值不直接推定硬件故障；样例节点已确认关机，其余节点电源状态未逐一核实。
5 个风扇读数是固件聚合通道，不能作为物理转子数量。
正常请求：配置身份后风扇 1 GET、PSU 8 GET；原库存各多 5 次身份请求。
使用独立受限验收库存，未修改现场 inventory.ini；未执行设备写操作。
原始响应、来源/时间/提交/哈希及逐节点批量 JSONL 保存在受限验收目录。
观测样例和回放不替代其他能力、其他固件、写操作及失败节点的独立验收。
