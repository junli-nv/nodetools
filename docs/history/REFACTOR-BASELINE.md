# 第一阶段基线 · 9a74960

[整改进度](REFACTOR-PLAN.md) · [旧版功能对照](../OEM-CROSSWALK.md) · [实机验收记录](../HARDWARE-VALIDATION.md)

## 代码与测试

按 git ls-files 的 Python 文件统计物理行，含注释、空行和包入口。运行时仅计 nodetools_runtime，测试单列。目录占比用于比较迁移前后代码位置。

| 目录范围 | 文件 | 行 | 运行时占比 |
| --- | ---: | ---: | ---: |
| OEM 公共层 | 7 | 1170 | 6.1% |
| 其他运行时 | 66 | 11724 | 61.1% |
| 厂商实现 | 92 | 6302 | 32.8% |
| 测试 | 68 | 12528 | — |

运行时 165 个文件，19196 行。厂商目录外共 12894 行（67.2%），其中仍有厂商特判。全套离线测试 1772 通过，耗时 24.32 秒。复测使用同一环境运行 python3 -m pytest -q。

## 样本与缺口

[硬件索引](../hardware/MANIFEST.json)中关联的具体型号如下。校验范围为 hardware 下 SHA256SUMS 的非空、非注释条目。空清单不计为样本。

| OEM / 角色 | 机型 | 已有固件 | 缺归档 | 回放缺口（固件 / 能力） |
| --- | --- | --- | --- | --- |
| hpe / compute | ProLiant DL325 Gen10 Plus | iLO 5 v2.96 | — | — |
| hpe / compute | ProLiant DL380 Gen11 | iLO 6 v1.80 | — | — |
| supermicro / compute | SYS-822GS-NBRT | 01.07.07.00（两份样本） | — | — |
| aivres-kaytus / compute | KR9288-X3-A0-F0-01 | 2.03.ef | 2.03.ee | 2.03.ef / macs |
| supermicro / compute | SYS-822GS-NB3RT | 01.07.04.00, 01.12.02.03 | 01.12.05.00 | 01.07.04.00 / macs, 01.12.02.03 / macs |
| delta / powershelf | NVIDIA_PMC | 3.1.6 | — | — |
| liteon / powershelf | PF-1333-7RB | r1.3.9 | — | — |
| liteon / powershelf | PF-1333-9RB | r1.3.9 | — | — |
| nvidia / nvswitch | N5500_LD | 88.0002.1962, 88.0002.1961 | — | — |
| smc / compute | GB NVL | 70.02.02.01 | — | — |
| wistron / compute | GB300 Bianca PDB | 01.05.26.0305 | — | — |
| dell / compute | PowerEdge XE9780 | 1.30.60.52 | — | — |

40 条校验和通过。样本 15，缺归档 2，回放缺口 3。历史验收另见 [NVL 记录](../NVL-VALIDATION.md)。样本、逐能力读验证、整机认证分别统计。

## 正常路径请求基线

[逐能力记录](../certified-reads.json)中有 90 条 verified 记录，覆盖 22 个命令。另有 13 个历史适配器的 25 个能力项待复核。按记录聚合请求数，含不同型号和固件。未列命令没有该表的请求基线，不推算为零。迁移后逐条比较路径、顺序、数量和结果行数。

| 命令 | 记录 | 请求次数 × 记录数 |
| --- | ---: | --- |
| nodebios | 1 | 2 × 1 |
| nodebootorder | 2 | 2 × 1, 13 × 1 |
| nodeeventlog | 1 | 1 × 1 |
| nodefan | 10 | 1 × 10 |
| nodefw | 1 | 3 × 1 |
| nodeinlet | 10 | 1 × 10 |
| nodeinventory | 1 | 45 × 1 |
| nodemacs | 9 | 1 × 5, 2 × 1, 7 × 1, 30 × 2 |
| nodemon | 10 | 1 × 2, 2 × 3, 3 × 3, 4 × 2 |
| nodenetboot | 1 | 5 × 1 |
| nodepower | 2 | 1 × 2 |
| nodepsu | 12 | 1 × 6, 2 × 2, 8 × 3, 13 × 1 |
| nodetemp | 10 | 1 × 8, 9 × 1, 10 × 1 |
| nodevm | 2 | 2 × 2 |
| nvswpsu | 2 | 1 × 2 |
| nvswtemp | 2 | 1 × 1, 3 × 1 |
| pseventlog | 1 | 3 × 1 |
| psfan | 3 | 1 × 3 |
| psinventory | 1 | 1 × 1 |
| pspower | 1 | 1 × 1 |
| pspsu | 5 | 1 × 2, 8 × 2, 13 × 1 |
| pstemp | 3 | 1 × 3 |

### 历史待复核

按原记录保留，不能从默认能力推导已认证范围。

- dell.hgx.Dell · fan, psu, temp
- lenovo.hgx.Lenovo · fan, psu
- smc.hgx.models.Smc · fan, psu
- ami.hgx.Ami · fan, psu
- byd.hgx.Byd · fan
- gigabyte.hgx.Gigabyte · fan, psu
- nvidia.hgx.dgx.Dgx · fan, psu
- wistron.nvl.common.Wistron · fan, psu
- aivres.hgx.models.Aivres · fan, psu
- compal.hgx.Compal · fan, psu
- netweb.hgx.Netweb · fan, psu
- lenovo.nvl.gb300.compute_tray.LenovoNvl · fan
- nvidia.hgx.dgx.DgxBlackwell · fan, psu
