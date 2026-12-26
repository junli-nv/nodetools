"""Vendor/BMC adapter namespace."""

HELP_EXAMPLES = {
    "nodeboot": (
        ("Dell XE9780", (
            ("After mounting the ISO, select the iDRAC virtual CD for one boot.",
             "挂载 ISO 后，选择 iDRAC 虚拟光驱进行一次性启动。"),
            "nodeboot dell01 cdrom",
        )),
    ),
    "nodenetboot": (
        ("Dell XE9780", (
            "nodenetboot dell01,dell02 list",
            "nodenetboot dell01,dell02 prefer --slot 6 --dry-run",
            ("IPv4 changes may replace IB bindings. All nodes are checked before writing.",
             "IPv4 变更可能替换已有 IB 绑定。写入前会预检全部目标节点。"),
            ("A failure during execution leaves other changes in place. Check jobs before reboot.",
             "执行失败时，其他节点的变更仍会保留。请在重启前逐台检查任务。"),
            "nodebios dell01,dell02 jobs",
        )),
    ),
    "nodevm": (
        ("Dell PowerEdge (HTTP)", (
            'nodevm dell01 mount http://192.0.2.10/iso/ubuntu.iso',
            'nodevm dell01 status',
            'nodevm dell01 eject',
        )),
    ),
    "nodefan": (
        ("Dell PowerEdge", (
            'nodefan dell01 max --dry-run',
            'nodefan dell01 max',
            'nodefan dell01 auto',
        )),
    ),
    "nodebios": (
        ("Dell XE9780", (
            'nodebios dell01 base --dry-run',
            'nodebios dell01 bf3-status',
            'nodebios dell01 bf3 --dry-run',
            'nodebios dell01 bf3',
            'nodebios dell01 apply --dry-run',
            'nodebios dell01 apply',
            'nodebios dell01 jobs',
        )),
    ),
}
