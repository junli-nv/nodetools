# nodetools

[English](README.en.md) · [文档索引](docs/README.md)

通过 Redfish、IPMI 和 SSH 管理通用服务器、HGX 服务器及 NVL 系统。提供传感器、供电、硬件清单和日志查询，以及启动、BIOS、虚拟介质和控制台管理入口。

## 快速开始

下载后可在仓库根目录直接运行，无需安装 nodetools 或创建虚拟环境。

- 需要 Python 3.8+ 和 requests 2.20+。urllib3 通常随 requests 自动安装。
- 仅使用 IPMI 或 SSH 时才需要相应的 ipmitool 或 ssh 客户端。

```bash
./nodetools --version
```

### Inventory

首次使用时创建本地清单：

```bash
cp -n inventory.example.ini inventory.ini
chmod 600 inventory.ini
```

编辑 `inventory.ini`，按[示例](inventory.example.ini)保留所需分组，替换示例地址和凭据，并填写厂商、平台及相应角色。已有清单可直接复用。

字段说明、旧清单迁移及 BCM/主机列表导入见[清单配置与导入](docs/COMMANDS.md#清单导入与节点选择)。

## 常用查询

将 `NODE`、`SWITCH`、`SHELF` 替换为清单中对应角色的主机名。

```bash
./nodelist --by-group
./nodepower NODE status --backend redfish
./nodefan NODE check
./nodepsu NODE --details
./nodemon NODE
./nodebootorder NODE
./nvswtemp SWITCH
./pspsu SHELF
```

使用 `./nodebios --help` 等命令查看各工具的用法。安装后也可直接使用 `nodebios`，或通过 `nodetools nodebios` 调用。

## 文档

| 用途 | 文档 |
| --- | --- |
| 命令、参数与操作流程 | [命令参考](docs/COMMANDS.md) |
| 机型、固件及功能支持范围 | [支持目录](docs/SUPPORTED_PLATFORMS.md) |
| 实机验证结果及待验证项 | [验证记录](docs/HARDWARE-VALIDATION.md) |
| 架构、适配及开发要求 | [开发指南](docs/DEVELOPMENT.md) |
| 全部文档与资料入口 | [文档索引](docs/README.md) |
