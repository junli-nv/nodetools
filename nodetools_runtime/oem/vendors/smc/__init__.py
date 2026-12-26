"""Vendor/BMC adapter namespace."""

HELP_EXAMPLES = {
    "nodevm": (
        ("Supermicro HGX (HTTP)", (
            'nodevm smc01 mount http://192.0.2.10/iso/ubuntu.iso',
            'nodevm smc01 status',
            'nodevm smc01 eject',
        )),
    ),
    "nodefan": (
        ("Supermicro HGX", (
            'nodefan smc01 max --dry-run',
            'nodefan smc01 max',
            'nodefan smc01 auto',
            ('auto selects Optimal or Standard according to the model.', 'auto 按机型恢复 Optimal 或 Standard 模式。'),
        )),
    ),
    "nodebios": (
        ("Supermicro HGX", (
            "nodebios 'smc[01-03]' opt --dry-run",
            'nodebios smc01 opt --dry-run',
            'nodebios smc01 opt',
            'nodebios smc01 pending',
            ('opt supports Intel CPUs only. The OS controls EPB.', 'opt 适用于 Intel，由操作系统控制 EPB。'),
            ('AMD opt is not implemented.', 'AMD 暂不支持 opt。'),
            ('SYS-822GS-NB3RT: verify pending values, then wait 4 min before power cycling.', 'SYS-822GS-NB3RT 核对待生效值后，等待 4 分钟再断电重启。'),
        )),
    ),
}
