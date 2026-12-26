"""Vendor/BMC adapter namespace."""

HELP_EXAMPLES = {
    "nodevm": (
        ("HPE DL380 Gen11 (HTTPS)", (
            'nodevm hpe-dl380-01 mount https://192.0.2.10/iso/ubuntu.iso',
            'nodevm hpe-dl380-01 status',
            'nodevm hpe-dl380-01 eject',
            ('If iLO reports ResetRequired, schedule an iLO reset before retrying.', '若 iLO 返回 ResetRequired，请安排重置 iLO 后再试。'),
        )),
    ),
    "nodefan": (
        ("HPE DL380 Gen11", (
            'nodefan hpe-dl380-01 --details',
            'nodefan hpe-dl380-01 max --dry-run',
            'nodefan hpe-dl380-01 max --node-timeout 210',
            'nodefan hpe-dl380-01 auto --node-timeout 210',
            ('auto restores OptimalCooling with a minimum of 0%.', 'auto 恢复 OptimalCooling 模式，最低转速设为 0%。'),
        )),
    ),
}
