"""Vendor/BMC adapter namespace."""

HELP_EXAMPLES = {
    "nodevm": (
        ("Aivres / KAYTUS (NFS)", (
            'nodevm aivres01 mount nfs://192.0.2.10/iso/ubuntu.iso',
            'nodevm aivres01 status',
            'nodevm aivres01 eject nfs://192.0.2.10/iso/ubuntu.iso',
            ('Unmount the NFS share after all images have been ejected.', '全部镜像弹出后，卸载 NFS 共享目录。'),
            'nodevm aivres01 umount',
        )),
    ),
    "nodefan": (
        ("Aivres / KAYTUS", (
            'nodefan aivres01 max --dry-run',
            'nodefan aivres01 max',
            'nodefan aivres01 auto',
        )),
    ),
    "nodebios": (
        ("Aivres / KAYTUS", (
            'nodebios aivres01 opt --dry-run',
            'nodebios aivres01 opt',
            'nodebios aivres01 pending',
            ('Reboot separately after opt. With base, the node may also restart immediately.',
             'opt 暂存配置后需另行重启。使用 base 时，节点可能立即重启。'),
        )),
    ),
}
