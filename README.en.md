# nodetools

[中文](README.md) · [Command reference](docs/COMMANDS.en.md) · [Documentation](docs/README.md)

Manage servers and NVL systems over Redfish, IPMI and SSH.
Use `node*` for compute nodes, `nvsw*` for NVSwitch trays and `ps*` for power shelves.

## Quick start

Use the repository launchers with Python 3.8+ and requests 2.20+, or install with `python3 -m pip install .` in a virtual environment.

```bash
cp -n inventory.example.ini inventory.ini
chmod 600 inventory.ini
```

## Inventory

Keep the groups you need in [inventory.ini](inventory.example.ini). Replace all sample addresses and credentials before connecting.

- Set `oem` to the system vendor and `platform` to `generic`, `hgx` or `nvl`.
- For NVL, specify `role` as `compute`, `nvswitch` or `powershelf`.
- `gpu` is optional and recommended. It can select a registered model without changing the platform.
- Provide `bmc_username`, `bmc_password`, `ipmi_bmc_username` and `ipmi_bmc_password`.

For BCM or existing `hosts.list` and `passwd.sh` files, see [inventory import](docs/COMMANDS.en.md#inventory-import-and-selection).

## Read examples

Replace `NODE` with an inventory hostname. No scan is required.

```bash
./nodelist --by-group
./nodepower NODE status --backend redfish
./nodefan NODE check
./nodepsu NODE --details
./nodemon NODE
./nodebios --help
```

## Verified models

| Platform | Selected hardware-verified reads by model |
| --- | --- |
| Generic | HPE ProLiant DL325 Gen10 Plus, DL380 Gen11 |
| HGX | Dell PowerEdge XE9780, SMC SYS-822GS-NB3RT, KAYTUS KR9288-X3-A0-F0-01 |
| NVL | SMC GB NVL, Wistron GB300 Bianca PDB |

Verification applies to specific capabilities and firmware. See the [support catalog](docs/SUPPORTED_PLATFORMS.md) for details and the [GB300 record](docs/NVL-VALIDATION.en.md) for prior Lenovo, SMC and Wistron role checks.
