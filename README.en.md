# nodetools

[中文](README.md) · [Documentation index](docs/README.md)

Manage generic servers, HGX servers and NVL systems over Redfish, IPMI and SSH. Query sensors, power state, hardware inventory and event logs, and manage boot settings, BIOS, virtual media and consoles.

## Quick start

Run directly from the repository root. Installing nodetools and creating a virtual environment are optional.

- Requires Python 3.8+ and requests 2.20+. Installing requests normally includes urllib3.
- IPMI and SSH operations require ipmitool and the ssh client, respectively.

```bash
./nodetools --version
```

### Inventory

Create a local inventory on first use:

```bash
cp -n inventory.example.ini inventory.ini
chmod 600 inventory.ini
```

Edit `inventory.ini` using the [example](inventory.example.ini). Keep the groups you need, replace sample addresses and credentials, and configure the vendor, platform and applicable role. Reuse an existing inventory where available.

See [inventory configuration and import](docs/COMMANDS.en.md#inventory-import-and-selection) for field definitions, inventory migration, BCM and host-list imports.

## Read examples

Replace `NODE`, `SWITCH` and `SHELF` with inventory hostnames for the corresponding roles.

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

Use commands such as `./nodebios --help` for usage. After installation, commands are also available as `nodebios` or through `nodetools nodebios`.

## Documentation

| Purpose | Document |
| --- | --- |
| Commands, options and operating procedures | [Command reference](docs/COMMANDS.en.md) |
| Supported models, firmware and capabilities | [Support catalog](docs/SUPPORTED_PLATFORMS.md) |
| Hardware validation results and pending checks | [Validation records](docs/HARDWARE-VALIDATION.en.md) |
| Architecture, adaptation and development requirements | [Developer guide](docs/DEVELOPMENT.en.md) |
| All documentation and evidence | [Documentation index](docs/README.md) |
