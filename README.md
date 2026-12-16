# nodetools

[English](README.en.md) · [命令参考](docs/COMMANDS.md) · [文档索引](docs/README.md)

通过 Redfish、IPMI 和 SSH 管理服务器及 NVL 系统。传感器和角色状态命令中，`node*` 管计算节点，`nvsw*` 管 NVSwitch，`ps*` 管电源架。通用管理查询另按用途选目标，例如 `nodefru` 也可读取电源架。

## 快速开始

安装 Python 3.8+ 和 requests 2.20+ 后可直接使用仓库里的命令，也可在虚拟环境中执行 `python3 -m pip install .`。

```bash
cp -n inventory.example.ini inventory.ini
chmod 600 inventory.ini
```

## Inventory

按[示例](inventory.example.ini)编辑 `inventory.ini`，保留需要的组，连接前替换所有示例地址和凭据。

- `oem` 填整机厂商，`platform` 选 `generic`、`hgx` 或 `nvl`。
- NVL 必填 `role`，取值为 `compute`、`nvswitch` 或 `powershelf`。
- `gpu` 可选，建议填写。它用于匹配已登记的机型，平台由 `platform` 决定。
- Redfish 凭据为 `bmc_username`、`bmc_password`。计算节点还须显式填写 `ipmi_bmc_username`、`ipmi_bmc_password`，即使两套相同。
- NVSwitch、电源架可省略整对 IPMI 凭据；填写时须成对。NVOS/OS SSH 使用独立的 `os_user`、`os_password`，不复用 BMC 覆盖参数。

使用 BCM、`hosts.list` 或 `passwd.sh` 时，参见[清单导入](docs/COMMANDS.md#清单导入与节点选择)。

## 常用查询

将 `NODE` 换成清单中的主机名，无需预先扫描。

```bash
./nodelist --by-group
./nodepower NODE status --backend redfish
./nodefan NODE check
./nodepsu NODE --details
./nodemon NODE
./nodebios --help
```

旧版清单请参阅[迁移步骤](docs/COMMANDS.md#迁移旧清单)。
使用 **nodebootorder NODE** 查询启动顺序。**nodeboot NODE** 必须指定 pxe、disk、bios 或 cdrom，省略动作会在访问设备前报错。

Wistron GB300 计算托盘上，**nodefru** 用 Redfish ID 区分多个系统。**nodemon** 缺少型号时使用清单中的厂商与 GPU 信息。**nodetemp** 在确认 SSD 传感器缺席后将空温度显示为 NA。

## 已验证机型

| 平台 | 已有实机读取验证的代表机型 |
| --- | --- |
| Generic | HPE ProLiant DL325 Gen10 Plus、DL380 Gen11 |
| HGX | Dell PowerEdge XE9780、SMC SYS-822GS-NB3RT、KAYTUS KR9288-X3-A0-F0-01 |
| NVL | SMC GB NVL、Wistron GB300 Bianca PDB |

验证范围按功能和固件划分。完整清单与控制能力见[支持目录](docs/SUPPORTED_PLATFORMS.md)，Lenovo、SMC、Wistron 的 GB300 三角色历史验证见[专项记录](docs/NVL-VALIDATION.md)。
