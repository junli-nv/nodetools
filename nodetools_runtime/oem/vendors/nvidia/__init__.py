"""Vendor/BMC adapter namespace."""

HELP_EXAMPLES = {
    "nodevm": (
        ("NVIDIA DGX B300 (NFS)", (
            'nodevm dgx-b300-01 mount nfs://192.0.2.10/iso/ubuntu.iso',
            'nodevm dgx-b300-01 status',
            'nodevm dgx-b300-01 eject nfs://192.0.2.10/iso/ubuntu.iso',
            ('Use stop only to restore a previously disabled service with all slots empty.', '仅当原服务为禁用状态且所有槽位已空时，执行 stop 恢复原状。'),
            'nodevm dgx-b300-01 stop',
        )),
        ("NVIDIA GB200 (SMB)", (
            'nodevm nvidia-gb200-01 mount smb://192.0.2.10/iso/ubuntu.iso',
            'nodevm nvidia-gb200-01 status',
            'nodevm nvidia-gb200-01 eject',
        )),
    ),
    "nodefan": (
        ("NVIDIA DGX", (
            'nodefan dgx01 max --dry-run',
            'nodefan dgx01 max',
            'nodefan dgx01 auto',
        )),
        ("NVIDIA GB200", (
            'nodefan nvidia-gb200-01 max --dry-run',
            'nodefan nvidia-gb200-01 max',
            'nodefan nvidia-gb200-01 auto',
        )),
    ),
}
