# GB300 只读抽查与批量核验 2026-12-14

在仓库根目录运行 `python3 -m pytest -q tests/test_gb300_read_audit.py`。快照路径见 [paths.json](paths.json)。两个脚本分别为 replay.py 和 check_cases.py。使用 baseline.json 对应版本，保留 Python 断言。前者按现场结果验证 43 个用例行数和五指标，后者检查五份异常样本。三份代表机快照按资源记录时间，非同一时刻全量镜像。日志、任务原文、IPMI、UPHY 和健康命令不在回放范围。NVOS 传感器响应独立保存。

清单 1960 台，1645 台身份完整，9 架 315 台未响应。每种已确认型号和固件选一台完整检查。批量可读不等于设备健康。首轮统计见 batch.json。

- 计算托盘 846 台风扇、供电均完整。五项监控首轮 833 台完整，其余 13 台复测恢复。温度首轮 833 台通过，复测恢复 9 台，再单独验证恢复 2 台，最终 844 台符合 57 字段规则，含允许为空的 4 项。另两台有额外 SSD 传感器缺失或聚合接口无响应。显式 Redfish 电源状态须指定 system_id=system，IPMI 独立验证。
- 交换托盘 423 台。NVOS HSC 422 台通过，1 台权限拒绝。另 1 台 BMC 温度仅两项，NVOS 八项可读。代表机 NVOS 25.02.4347，UPHY 144/144。BMC 电源集合为空，不等于没有 HSC。
- 电源架 376 台 PSU、风扇和温度字段完整。两台 5 号 PSU 持续 Critical / Disabled，输出 0 W。通用固件接口访问 Systems 返回 400，psinventory 读取四组件成功。
