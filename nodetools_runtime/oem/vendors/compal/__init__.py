"""Vendor/BMC adapter namespace."""

HELP_EXAMPLES = {
    "nodevm": (
        ("Compal (SMB)", (
            'nodevm compal01 mount smb://192.0.2.10/iso/ubuntu.iso',
            'nodevm compal01 status',
            'nodevm compal01 eject',
            ('If eject fails, stop the original image and check again.', '弹出失败时，用原镜像地址停止重定向并复查。'),
            'nodevm compal01 stop smb://192.0.2.10/iso/ubuntu.iso',
            'nodevm compal01 status',
        )),
    ),
    "nodefan": (
        ("Compal", (
            'nodefan compal01 max --dry-run',
            'nodefan compal01 max',
            'nodefan compal01 auto',
        )),
    ),
}
