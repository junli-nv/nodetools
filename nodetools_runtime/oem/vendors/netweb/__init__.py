"""Vendor/BMC adapter namespace."""

HELP_EXAMPLES = {
    "nodevm": (
        ("Netweb (SMB)", (
            'nodevm netweb01 mount smb://192.0.2.10/iso/ubuntu.iso',
            'nodevm netweb01 status',
            'nodevm netweb01 eject',
        )),
    ),
    "nodefan": (
        ("Netweb", (
            'nodefan netweb01 low --dry-run',
            'nodefan netweb01 opt --dry-run',
            'nodefan netweb01 max --dry-run',
            'nodefan netweb01 max',
            'nodefan netweb01 auto',
            ('low selects fixed 50% PWM. opt selects fixed 80% PWM. Both affect all channels.', 'low 固定为 50% PWM，opt 固定为 80% PWM，均作用于全部通道。'),
        )),
    ),
}
