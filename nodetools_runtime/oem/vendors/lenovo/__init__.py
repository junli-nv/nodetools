"""Vendor/BMC adapter namespace."""

HELP_EXAMPLES = {
    "nodevm": (
        ("Lenovo GB300 (SMB)", (
            'nodevm lenovo-gb300-01 mount smb://192.0.2.10/iso/ubuntu.iso --vm-user "$SMB_USER" --vm-password "$SMB_PASSWORD"',
            'nodevm lenovo-gb300-01 status',
            'nodevm lenovo-gb300-01 eject smb://192.0.2.10/iso/ubuntu.iso',
            ('To disable Remote Media after ejecting the image, run', '如需关闭远程介质服务，先弹出镜像，再执行以下命令。'),
            'nodevm lenovo-gb300-01 stop',
        )),
    ),
    "nodefan": (
        ("Lenovo HGX", (
            'nodefan lenovo01 max --dry-run',
            'nodefan lenovo01 max',
            'nodefan lenovo01 auto',
        )),
        ("Lenovo GB300", (
            'nodefan lenovo-gb300-01 max --dry-run',
            'nodefan lenovo-gb300-01 max',
            'nodefan lenovo-gb300-01 auto',
        )),
    ),
    "nodebios": (
        ("Lenovo", (
            'nodebios lenovo01 bf3-status',
            'nodebios lenovo01 bf3 --dry-run',
            'nodebios lenovo01 bf3',
        )),
    ),
}
