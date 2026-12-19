# nodetools

[English](README.en.md) · [文档索引](docs/README.md)

nodetools 用于批量管理多厂商通用服务器、HGX 服务器和 NVL 系统。按节点名、范围或分组查询网卡 MAC、功耗、温度和硬件清单，也可管理电源、启动顺序和 BIOS。

## 运行环境

需要 Python 3.8+、requests 2.20+、urllib3、ipmitool 和 ssh。

## 支持机型

查看[支持目录](docs/SUPPORTED_PLATFORMS.md)中的机型、固件和实测功能。以下命令可离线查询 SMC HGX 机型及配置示例。

```bash
./nodetools inventory platforms --oem smc --platform hgx --examples
```

## 快速开始

在仓库根目录创建 `inventory.ini`。以下示例包含两台 SMC HGX 服务器。将示例 IP 替换为对应的 BMC 地址，填写实际账号和密码。其他机型见[示例清单](inventory.example.ini)。

```ini
[smc_hgx]
smc-gpu01 host=192.0.2.31 gpu=b200
smc-gpu02 host=192.0.2.32 gpu=b300

[smc_hgx:vars]
oem=smc
platform=hgx
bmc_username=ADMIN
bmc_password=CHANGE_ME
ipmi_bmc_username=ADMIN
ipmi_bmc_password=CHANGE_ME
```

限制清单访问权限，在本地核对分组和节点范围。

```bash
chmod 600 inventory.ini
./nodelist --by-group
```

确认 `smc_hgx` 组显示 `smc-gpu[01-02]` 后，查询第一台服务器的网卡 MAC 地址。

```bash
./nodemacs smc-gpu01
```

## 常用查询

按范围查询 MAC 地址和运行状态，按组查看电源模块详情。

```bash
./nodemacs 'smc-gpu[01-02]'
./nodemon 'smc-gpu[01-02]'
./nodepsu --group smc_hgx --details
```

配置[示例清单](inventory.example.ini)中的 NVL 交换机和电源架后，可分别查询交换机温度和电源架状态。

```bash
./nvswtemp smc-nvswitch01
./pspsu smc-powershelf01
```

用 `./nodetools --help-zh` 查看命令列表，或用 `./nodemacs --help-zh` 查看单个命令的参数。

## 文档

[清单配置与导入](docs/COMMANDS.md#清单导入与节点选择) · [命令参考](docs/COMMANDS.md) · [实机验证](docs/HARDWARE-VALIDATION.md) · [开发指南](docs/DEVELOPMENT.md)
