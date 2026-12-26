"""Vendor/BMC adapter namespace."""

HELP_EXAMPLES = {
    "nodevm": (
        ("Wistron GB300 (SMB)", (
            'nodevm wistron-gb300-01 mount smb://192.0.2.10/iso/ubuntu.iso',
            'nodevm wistron-gb300-01 status',
            'nodevm wistron-gb300-01 eject smb://192.0.2.10/iso/ubuntu.iso',
        )),
    ),
    "nodefan": (
        ("Wistron GB300", (
            'nodefan wistron-gb300-01 max --dry-run',
            'nodefan wistron-gb300-01 max',
            'nodefan wistron-gb300-01 auto',
        )),
    ),
}
