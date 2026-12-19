# nodetools

[中文](README.md) · [Documentation index](docs/README.md)

Use nodetools to manage fleets of general-purpose servers, HGX servers and NVL systems across vendors. Select nodes by name, range or group to query MAC addresses, power draw, temperatures and hardware inventory or manage power, boot order and BIOS settings.

## Requirements

Requires Python 3.8+, requests 2.20+, urllib3, ipmitool, and ssh.

## Supported models

See the [support catalog](docs/SUPPORTED_PLATFORMS.md) for models, firmware and verified capabilities. List SMC HGX models and example configurations offline.

```bash
./nodetools inventory platforms --oem smc --platform hgx --examples
```

## Quick start

Create `inventory.ini` in the repository root. This example defines two SMC HGX servers. Replace each `host` with its BMC address and set the usernames and passwords. See the [sample inventory](inventory.example.ini) for other models.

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

Restrict access to the inventory and verify group membership locally.

```bash
chmod 600 inventory.ini
./nodelist --by-group
```

Check that `smc_hgx` lists `smc-gpu[01-02]`, then query the first server for its network interface MAC addresses.

```bash
./nodemacs smc-gpu01
```

## Common queries

Query MAC addresses and monitor readings by range, then inspect power supplies by group.

```bash
./nodemacs 'smc-gpu[01-02]'
./nodemon 'smc-gpu[01-02]'
./nodepsu --group smc_hgx --details
```

After configuring the NVL switch and power shelf from the [sample inventory](inventory.example.ini), query switch temperatures and power shelf supplies.

```bash
./nvswtemp smc-nvswitch01
./pspsu smc-powershelf01
```

Use `./nodetools --help` to list commands or `./nodemacs --help` for command-specific options.

## Documentation

[Inventory and import](docs/COMMANDS.en.md#inventory-import-and-selection) · [Command reference](docs/COMMANDS.en.md) · [Hardware validation](docs/HARDWARE-VALIDATION.en.md) · [Developer guide](docs/DEVELOPMENT.en.md)
