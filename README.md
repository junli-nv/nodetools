# nodetools

[English](README.en.md) · [文档索引](docs/README.md) · [用户手册](userguide/README.md)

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

## 基础健康检查

检查服务器风扇和电源模块的健康状态。

```bash
./nodefan smc-gpu01 check
./nodepsu smc-gpu01
```

按[示例清单](inventory.example.ini)配置 NVL 设备后，检查电源架各电源模块的健康状态和交换机温度。

```bash
./pspsu smc-powershelf01
./nvswtemp smc-nvswitch01
```

## 批量查询

```bash
./nodemacs 'smc-gpu[01-02]'
./nodemon 'smc-gpu[01-02]'
```

## AI 辅助机型适配

[项目开发与验收规则](AGENTS.md)

在项目根目录启动 Codex 等 AI 编码工具，将以下提示词中的 HGX001 换成清单中的节点名。

> 请阅读 AGENTS.md，按新机型认证流程为 HGX001 添加支持。先检查已有快照，仅在资料不足时补采。真机操作限于只读。完成代码适配和离线回归，分别报告离线测试结果、真机验证结果和待验证项。

机型复验、固件兼容性检查和功能扩展等任务见[认证流程与提示词模板](docs/templates/procedure.md)。

新机型适配可用 Shell 和 jq 探索 Redfish 字段，详见 [PSU 开发示例](docs/DEVELOPMENT.md#shell-prototype)。

## 文档

[清单配置与导入](docs/COMMANDS.md#清单导入与节点选择) · [命令参考](docs/COMMANDS.md) · [批量日志分析](docs/LOG-ANALYSIS.md) · [实机验证](docs/HARDWARE-VALIDATION.md) · [开发指南](docs/DEVELOPMENT.md)
