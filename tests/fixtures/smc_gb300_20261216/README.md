# SMC GB300 现场只读样本 / Read-only field samples

2026-12-16，按机型抽样。此目录独立于历史归档，不代表完整 Redfish 树或全量验收。
Each gzip file is an independent JSON object accepted by Redfish Replay after decompression.
Only successful responses are retained. Identifiers are masked and action metadata removed.
Requests can overlap earlier archives. Do not merge different shelf cases.

| File stem | Sample | HTTP 200 |
|---|---|---:|
| compute | SMC GB NVL, four GPU sensor collections, CPU, PCIe, firmware and power | 194 |
| switch | N5500_LD, both ASIC sensor collections and NVLink fabric metrics | 61 |
| 7rb | Lite-On PF-1333-7RB, six modules | 6 |
| 9rb | Lite-On PF-1333-9RB, six modules | 6 |
| partial | PF-1333-9RB, five modules reported | 6 |
| empty | PF-1333-9RB, zero modules reported | 6 |

缺读数不能直接判定硬件故障。两种 PSU 接口在异常样本中返回相同数量。
Use Power/Oem/LiteOn/PowerUnits for OEM data. Short PowerUnits links returned 404.

nvos.json contains two independent SSH samples with seven temperature readings each.
The hwmon lines are input mV, mA, µW and seven alarm flags in nvos._HSC order.
A third SSH attempt returned 255 and is excluded. No output power is inferred.

Run from the repository root with no hardware access.

    python3 -m pytest -q tests/test_smc_gb300_field_samples.py
    (cd tests/fixtures/smc_gb300_20261216 && sha256sum -c SHA256SUMS)
