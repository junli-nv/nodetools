"""Vendor/BMC adapter namespace."""

HELP_EXAMPLES = {
    "nodevm": (
        ("Gigabyte GB300 (SMB)", (
            'nodevm gigabyte-gb300-01 mount smb://192.0.2.10/iso/ubuntu.iso',
            'nodevm gigabyte-gb300-01 status',
            'nodevm gigabyte-gb300-01 eject',
        )),
    ),
    "nodefan": (
        ("Gigabyte B300", (
            'nodefan gigabyte-b300-01 max --dry-run',
            'nodefan gigabyte-b300-01 max',
            'nodefan gigabyte-b300-01 auto',
            ('max switches all fans to manual full speed.', 'max 将全部风扇切换为手动全速。'),
        )),
        ("Gigabyte GB300", (
            'nodefan gigabyte-gb300-01 max --dry-run',
            'nodefan gigabyte-gb300-01 max',
            'nodefan gigabyte-gb300-01 auto',
            ('max switches all fans to manual full speed.', 'max 将全部风扇切换为手动全速。'),
        )),
    ),
}
