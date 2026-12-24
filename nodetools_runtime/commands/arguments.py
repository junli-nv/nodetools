"""Command-line argument parsing.

The command surface mirrors the legacy ``node*`` scripts: the **prefix** names
the node role and the **suffix** names the subject, e.g. ``nodepsu``,
``nodelist``, ``nvswtemp``, ``pspsu``::

    node  -> compute tray     fan / psu / temp
    nvsw  -> NVSwitch         psu / temp
    ps    -> power shelf      fan / psu / temp

GBXX needs all three prefixes; BXX only ``node*``.  ``nodelist``/``nodeping``
are role-agnostic and cover the whole inventory.  ``nodetools <command>``
still works, and the legacy short names (``list``/``ping``) are aliases.
"""

import argparse

from nodetools_runtime.commands.help_language import ChineseHelp, LocalizedArgumentParser
from nodetools_runtime.config import (
    CAPS,
    DEFAULT_INVENTORY,
    DEFAULT_JOBS,
    DEFAULT_TIMEOUT,
    INFO_SUBJECTS,
    ROLE_PREFIXES,
)

SUBJECTS = CAPS

# command name -> (role, capability)
SENSOR_COMMANDS = {
    "{}{}".format(prefix, subject): (role, subject)
    for prefix, role in ROLE_PREFIXES.items()
    for subject in SUBJECTS
    if (role, subject) != ("nvswitch", "fan")
}

# ``nodeinlet`` checks the compute-tray air intake only: NVSwitch trays and power
# shelves have no chassis inlet sensor, so this subject is not fanned out over
# the other role prefixes.
SENSOR_COMMANDS["nodeinlet"] = ("compute", "inlet")

# command name -> (role, subject) for the info subjects (power/eventlog/...).
INFO_COMMANDS = {
    "{}{}".format(prefix, subject): (role, subject)
    for subject, roles in INFO_SUBJECTS.items()
    for prefix, role in ROLE_PREFIXES.items()
    if role in roles
}

COMMAND_ALIASES = {"list": "nodelist", "ping": "nodeping"}

# programs (argv[0]) that dispatch straight to a command
NODE_PROGRAMS = (
    tuple(SENSOR_COMMANDS)
    + tuple(INFO_COMMANDS)
    + ("nvswhc", "nvswuphy")
    + ("nodelist", "nodeping", "nodeconsole", "nodemon", "nodealive")
)


_COMMAND_HELP = {
    "fan": """Read fan speeds or set an OEM fan mode.
  status   Show the model-defined unit (RPM or percent), without switching on missing data.
  check    Show each fan's speed and health.
  auto     Restore BMC control (SMC: Optimal/Standard; HPE: OptimalCooling, minimum 0%).
  max      Select the highest supported fan mode (Gigabyte B300/GB300: all fans manual full speed).
  low      Netweb: fixed 50% PWM on all fan channels.
  opt      Netweb: fixed 80% PWM on all fan channels.""",
    "psu": "Read each PSU's health and available power readings. Use --details for identification and input/output watts.",
    "temp": "Read temperatures by sensor ID and name, with health and the reading in Celsius.",
    "inlet": "Show one intake temperature per node. Use check for threshold status.",
    "power": """Read or control power.
  status   Show power state (default).
  on/off   Power on or force power off.
  shutdown Request graceful OS shutdown (IPMI soft / Redfish GracefulShutdown).
  cycle    Power off and back on.
  reset    Restart without a full power cycle, where supported.
  reseat   Request an OEM-specific virtual reseat, where supported.""",
    "eventlog": """Read or clear hardware event logs.
  status   Read the default logs.
{bmc}{hmc}  clear    Erase the hardware event log entries, where supported.""",
    "inventory": "List installed firmware versions. Select --details for hardware identity or --tasks for Redfish task status.",
    "boot": """Set the next boot device. Reboot separately.
  The generic path tries IPMI first, then Redfish Once when supported.
  pxe      Boot from the network. ACTION is required.
  disk     Boot from local storage.
  bios     Enter firmware setup (verified one-time UEFI on Supermicro B300).
  cdrom    Boot from optical media. Dell XE9780 defaults to iDRAC VCD-DVD.
  clear    Cancel the Redfish boot override without changing BootOrder.""",
    "bootorder": "Read the current boot device order.",
    "netboot": """Find PXE ports and set persistent network boot priority.
  list/status  List matching PXE ports (default, read-only).
  prefer       Move matching PXE entries ahead of other entries.
               Defaults to IPv4. Use --family all for both families.
               Use --dry-run to see the complete proposed boot order.
  pxe          Legacy OEM action without a port selector.
""",
    "macs": "Read complete network interface records, including management interfaces provided by the OEM. DGX B300 reads host and BMC EthernetInterfaces only.",
    "bios": """Read or change BIOS settings.
  status   Read active settings (default).
  jobs     List BIOS configuration jobs (XE9780).
  apply    Schedule pending BIOS settings per node without reboot (XE9780).
  bf3-status  Read BlueField NIC/DPU mode configuration (Dell/Lenovo, read-only).
  pending  Read staged settings, where supported.
  base     Write the nodetools OEM preset with SNC and CPU virtualization
           disabled. Supermicro SYS-822GS-NB3RT verifies pending values
           and requires a separate power cycle after 4 minutes.
           Aivres may also restart immediately.
  opt      Stage a capability-checked OEM BIOS candidate profile.
           SMC: Intel only; OS controls EPB. SMC AMD opt is not implemented.
           Aivres/KAYTUS: Intel SNC off; AMD NPS1; CPU virtualization off.
           SMC requires firmware BIOS option descriptions.
           KAYTUS KR9288 BIOS 04.00.07 also supports known value mappings.
           Optional KAYTUS candidates are selected individually; exclusions are shown.
           Manual --set remains available. Use --dry-run to preview.
           Never reboots; performance not yet validated.
  bf3      Stage the OEM BlueField-3 preset: Dell NIC mode, Lenovo port settings,
           or NVL EGM/PCIe option-ROM settings. Reboot separately.""",
    "vm": """Inspect or control BMC virtual media.
  status            Show the selected or mounted image (default).
  diagnose          Diagnose an HTTP/HTTPS image URL and server return routing.
  mount/insert URL  Attach an ISO. Supported URL schemes depend on the OEM.
                    Use an NFS or Samba server IP or hostname reachable from
                    the BMC. The BMC connects to the server to read the ISO.
  eject/umount      Detach the image.
  DGX B300 01.01.44 uses NFS ISO URLs. Specify a URL if multiple CDs are mounted. Stop disables Remote Media only when all slots are empty.
  stop [URL]        OEM-specific stop. On Lenovo GB300, eject first, then
                    use stop to disable Remote Media.
  enable/media/lic  OEM-specific enablement, media information or license view.
""",
}


_COMMAND_HELP_EPILOG = {
    "netboot": """Examples
  nodenetboot 'HGX[600-602]' list
  nodenetboot HGX600 status
  nodenetboot xe9780-01,xe9780-02 prefer --slot 6 --dry-run
  nodenetboot 'HGX[600-602]' prefer --type cx7 --dry-run
  nodenetboot 'HGX[600-602]' prefer --type bf3 --slot 3 --port 1 --dry-run
  nodenetboot HGX601 prefer --uefi-path 'Acpi(0x168E09,0x133)/Pci(0x2,0x0)' --port 2 --dry-run

Run list first to see available types and positions. An unknown value is shown
as -. Use a UEFI path from the list when the slot or PCI address is unavailable.
XE9780 IPv4 prefer checks all targets before writing. Existing IB bindings may be replaced.
Check each job before reboot. Execution failures do not roll back other nodes.
Other supported models keep matched entries in relative order. Reboot separately.""",
    "vm": """Examples
  nodevm HGX390 status
  nodevm dgx-02 mount nfs://192.0.2.5/iso/probe.iso
  nodevm dgx-02 status
  nodevm dgx-02 eject
  nodevm dgx-02 stop
  nodevm 'HGX[510-512]' status
  nodevm HGX512 diagnose http://192.0.2.10/isos/probe.iso
  nodevm HGX512 diagnose http://192.0.2.10/isos/probe.iso --capture 10
  nodevm HGX512 diagnose http://192.0.2.10/isos/probe.iso --client-ip 198.51.100.7 --ingress mgmt0
  nodevm dl380 status
  nodevm dl380 mount http://files.example.com/probe.iso
  nodevm dl380 eject

Diagnose never mounts media or changes routes. Run it on the media server for
server-side checks. --capture requires tcpdump privileges and one selected node;
trigger one authorized mount separately during the observation window. NAT sources
must be correlated to that mount. Suggested route/rule and rollback commands are
printed only; ambiguous gateways require --gateway. BMC reachability remains
unverified until the mount task completes and inserted state is read back.
See docs/VIRTUAL-MEDIA-NETWORK.md for the troubleshooting procedure.

Mount/insert checks service readiness first and may enable RemoteMedia.
An enabled service is left enabled; an unconfirmed enable stops the mount.
Status and eject do not enable services.

HPE DL380 Gen11 supports verified HTTP/HTTPS optical media. Use eject without a URL
for a single mounted CD. A supplied URL must match the mounted image.
If iLO reports pending network settings or ResetRequired after enabling media,
mount stops. Reset iLO separately during an approved window, then retry.
Separate share credentials and CIFS are not verified on this model.

Lenovo GB300 CIFS example
  node=gb300-ctr-01
  image=smb://files.example.com/isos/example.iso
  ./nodevm "$node" mount "$image" --vm-user "$SMB_USER" --vm-password "$SMB_PASSWORD"
  ./nodevm "$node" status
  ./nodevm "$node" eject "$image"
  ./nodevm "$node" stop "$image"
  ./nodevm "$node" status

Set SMB_USER and SMB_PASSWORD to the share credentials first. Run
lsblk -o NAME,TYPE,LABEL,MODEL on the compute host before ejecting.
See --help-full for timeout options.""",
}


class _CommandHelp(argparse.RawDescriptionHelpFormatter):
    _shared = {
        "help", "inventory", "group", "all", "jobs",
        "action_opt", "user", "password", "ipmi_env", "no_cache",
        "errors_only", "cipher", "reconnect", "reconnect_attempts", "reconnect_delay",
        "fan_profiles", "psu_voltage", "psu_power_factor", "log_file", "log_dir", "no_log",
    }

    def add_usage(self, usage, actions, groups, prefix=None):
        actions = [action for action in actions if action.dest not in self._shared]
        super().add_usage(usage, actions, groups, prefix)

    def add_argument(self, action):
        if action.dest in self._shared or action.dest in ("noderange", "selector", "action"):
            return
        super().add_argument(action)


class _FullHelpAction(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        formatter = parser.formatter_class
        try:
            parser.formatter_class = argparse.RawDescriptionHelpFormatter
            parser.print_help()
        finally:
            parser.formatter_class = formatter
        parser.exit()


class _CommandParser(LocalizedArgumentParser):
    def __init__(self, **kwargs):
        kwargs.setdefault("formatter_class", _CommandHelp)
        super().__init__(**kwargs)
        _add_common_flags(self)


def _add_common_flags(parser):
    parser.add_argument("--help-full", action=_FullHelpAction, nargs=0,
                        help="show all options, including common options")
    parser.add_argument("--help-full-zh", action=ChineseHelp, nargs=0, help="show full help in Chinese")
    parser.add_argument("-x", "--debug", action="store_true", default=argparse.SUPPRESS,
                        help="show diagnostic information on stderr")


def normalize_command(name):
    return COMMAND_ALIASES.get(name, name)


def _add_inventory_opt(parser):
    parser.add_argument("-i", "--inventory", default=None, help="inventory file")


def _add_selection(parser):
    parser.add_argument("selector", nargs="*", metavar="HOSTS", help="hostlist expression / group")
    _add_inventory_opt(parser)
    parser.add_argument("--group", action="append", default=[], help="select a group")
    parser.add_argument("--all", action="store_true", help="select every host")


def add_timeout_options(parser, *, default=None):
    parser.add_argument("--timeout", type=float, default=default,
                        help="seconds per request; overrides inventory")
    parser.add_argument("--node-timeout", type=float, default=default,
                        help="total seconds per node; overrides inventory")


def _add_read_opts(parser):
    _add_inventory_opt(parser)
    parser.add_argument("--group", action="append", default=[], help="select a group")
    parser.add_argument("--all", action="store_true", help="select every host")
    parser.add_argument("--jobs", type=int, default=None, help="parallel workers")
    add_timeout_options(parser)


def _add_sensor_opts(parser):
    parser.add_argument(
        "noderange",
        metavar="HOSTS",
        nargs="?",
        help="nodelist expression (defaults to every host of the role)",
    )
    parser.add_argument(
        "action",
        metavar="ACTION",
        nargs="?",
        default=None,
    )
    _add_read_opts(parser)
    parser.add_argument("--summary", action="store_true", default=None, help="per-node summary")
    parser.add_argument("--errors-only", action="store_true", help="only non-OK lines")
    parser.add_argument(
        "-a",
        "--action",
        dest="action_opt",
        default=None,
        help="control action (alias for the positional action)",
    )
    parser.add_argument("--user", default=None, help="override BMC username")
    parser.add_argument("--password", default=None, help="override BMC password")
    parser.add_argument(
        "--ipmi-env",
        action="store_true",
        help="pass the IPMI password via IPMI_PASSWORD (ipmitool -E)",
    )
    parser.add_argument("--no-cache", action="store_true", help="skip caches")


def _add_info_opts(parser, subject, role):
    parser.add_argument(
        "noderange",
        metavar="HOSTS",
        nargs="?",
        help="nodelist expression (defaults to every host of the role)",
    )
    parser.add_argument("action", nargs="?", metavar="ACTION")
    if subject == "netboot":
        for flag, help_text in (
            ("type", "adapter family such as bf3, cx6, cx7, cx8"),
            ("vendor", "adapter vendor"),
            ("slot", "reported physical slot"),
            ("port", "reported port number"),
            ("pci", "reported PCI domain:bus:device.function"),
            ("link", "reported link technology"),
            ("mac", "adapter MAC address"),
            ("uefi-path", "UEFI device path or component prefix"),
        ):
            parser.add_argument("--" + flag, help=help_text)
        parser.add_argument("--family", choices=("ipv4", "ipv6", "all"), help="PXE address family")
        parser.add_argument("--dry-run", action="store_true", help="preview persistent changes")
    if subject == "boot":
        parser.add_argument("--persistent", action="store_true",
                            help="keep PXE, disk or CD boot until clear (requires --backend redfish)")
    if role == "compute" and subject in ("power", "boot"):
        parser.add_argument("--backend", choices=("ipmi", "redfish"),
                            help=("force a management backend" if subject == "boot"
                                  else "management backend (default ipmi)"))
    if subject == "vm":
        parser.add_argument("--capture", dest="vm_capture", type=float, metavar="SECONDS",
                            help="diagnose: passively observe TCP headers for up to 60 seconds; no mount")
        parser.add_argument("--client-ip", dest="vm_client_ip", metavar="IP",
                            help="diagnose: actual source IP observed at the media server, including NAT")
        parser.add_argument("--ingress", dest="vm_ingress", metavar="INTERFACE",
                            help="diagnose: observed incoming interface; pair with --client-ip")
        parser.add_argument("--gateway", dest="vm_gateway", metavar="IP",
                            help="diagnose: confirmed ingress gateway when automatic inference is ambiguous")
        parser.add_argument(
            "image",
            nargs="?",
            default=None,
            help="ISO location, e.g. smb://host/share/x.iso, nfs://host/dir/x.iso",
        )
        parser.add_argument("--vm-user", default=None, help="virtual-media username")
        parser.add_argument(
            "--vm-password", default=None, help="virtual-media password"
        )
    if subject == "bios":
        parser.add_argument("--boot-order", help="confirm exact pending BootOrder for apply (comma-separated)")
        parser.add_argument("--dry-run", action="store_true",
                            help="preview opt, base, BF3 NIC mode or apply without writing")
        parser.add_argument(
            "--set", dest="bios_updates", action="append", metavar="KEY=VALUE",
            help="stage a BIOS attribute on supported OEMs without rebooting (repeatable)",
        )
    if subject == "inventory":
        view = parser.add_mutually_exclusive_group()
        view.add_argument(
            "--details", action="store_true",
            help="show Redfish hardware model, manufacturer, and serial number",
        )
        if role == "compute":
            view.add_argument("--gpu-identity", action="store_true", help="show GPU IDs, serial numbers, UUIDs and part numbers")
            view.add_argument("--gpu", action="store_true", help="show GPU serial numbers")
            view.add_argument("--sensors", action="store_true", help="read complete DGX OEM telemetry metric reports")
        view.add_argument("--tasks", action="store_true", help="show Redfish task states")
    _add_inventory_opt(parser)
    parser.add_argument("--group", action="append", default=[], help="select a group")
    parser.add_argument("--all", action="store_true", help="select every host")
    parser.add_argument("--errors-only", action="store_true", help="only non-OK lines")
    parser.add_argument("--jobs", type=int, default=None, help="parallel workers")
    add_timeout_options(parser)
    parser.add_argument(
        "-a",
        "--action",
        dest="action_opt",
        default=None,
        help="control action (alias for the positional action)",
    )
    parser.add_argument("--user", default=None, help="override BMC username")
    parser.add_argument("--password", default=None, help="override BMC password")
    parser.add_argument(
        "--ipmi-env",
        action="store_true",
        help="pass the IPMI password via IPMI_PASSWORD (ipmitool -E)",
    )
    parser.add_argument("--no-cache", action="store_true", help="skip caches")


def _add_output_options(parser, formats=("text", "json"), default="text"):
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--format", choices=formats, default=default, help=f"output format (default {default})")
    output.add_argument("--json", dest="format", action="store_const", const="json", help="one JSON record per node")


def add_examples(parser, *commands):
    parser.epilog = ((parser.epilog + "\n\n") if parser.epilog else "") + "Examples\n" + "\n".join(
        "  " + command for command in commands
    )


def build_parser():
    parser = LocalizedArgumentParser(
        prog="nodetools",
        description="Manage general-purpose servers, HGX servers and NVL systems over Redfish, IPMI and SSH.",
        epilog="Run COMMAND --help for options. Also available: nodefw, nodetask, nodebmc, nodefru, nodeos. See docs/COMMANDS.en.md for inventory, credentials and timeouts.",
    )
    parser.formatter_class = argparse.RawDescriptionHelpFormatter
    add_examples(parser, "nodetools inventory platforms --oem smc --platform hgx --examples",
                 "nodetools nodelist --by-group", "nodetools nodemacs smc-gpu01",
                 "nodetools nodemon 'smc-gpu[01-02]'")
    _add_common_flags(parser)
    parser.add_argument("--version", action="store_true", help="print version")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND", parser_class=_CommandParser)

    redfish = sub.add_parser("redfish", help="export and replay Redfish snapshots")
    redfish_sub = redfish.add_subparsers(dest="snapshot_command", required=True)
    dump = redfish_sub.add_parser(
        "dump", help="capture one BMC with parallel endpoint reads",
        description="Capture a BMC snapshot. Progress is shown on interactive terminals. "
                    "Use -x to show progress when redirecting output.",
    )
    dump.add_argument("host", help="one host from inventory")
    dump.add_argument("-i", "--inventory", help="inventory file")
    dump.add_argument("-o", "--output", required=True, help="new snapshot file")
    dump.add_argument("--workers", type=int, default=4, help="concurrent requests to this BMC (default 4)")
    dump.add_argument("--seconds", "--node-timeout", type=float, default=60, help="capture budget in seconds (default 60)")
    dump.add_argument("--max-requests", type=int, default=600, help="request limit (default 600)")
    dump.add_argument("--timeout", type=float, help="override the Redfish response timeout")
    dump.add_argument("--path", action="append", default=[], help="require a Redfish resource (repeatable). Missing resources leave a partial snapshot and exit 1")
    replay = redfish_sub.add_parser("replay", help="run a read-only command from a snapshot")
    replay.add_argument("file", help="snapshot JSON file")
    replay.add_argument("snapshot_tool", metavar="COMMAND", help="a Redfish read command such as nodefan")
    replay.add_argument("action", nargs="?", choices=("status", "check", "pending"))
    replay.add_argument("--details", action="store_true", help="show detailed PSU fields or hardware inventory")
    replay.add_argument("--system-model", help="use a verified system model when selecting the offline adapter")
    replay.add_argument("--expect-rows", type=int, help="verify the exact number of output rows")
    replay.add_argument("--expect-path", action="append", metavar="URI",
                        help="verify an exact successful GET path in order (repeatable)")

    inv = sub.add_parser("inventory", help="inventory management")
    inv_sub = inv.add_subparsers(dest="inventory_command")
    merge = inv_sub.add_parser(
        "import", help="import hosts and credentials into inventory.ini",
        description="Create or merge hosts.list and passwd.sh into an inventory. Preserve existing host settings and conflicting addresses.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    from nodetools_runtime.core.inventory import PLATFORMS
    merge.add_argument("--oem", required=True, type=str.lower, help="system vendor for this batch")
    merge.add_argument("--gpu", help="optional GPU label, e.g. b300, l20 or gb300")
    merge.add_argument("--platform", required=True, type=str.lower, choices=PLATFORMS)
    merge.add_argument("source", metavar="HOSTS_LIST", help="legacy host list")
    merge.add_argument("passwd_file", metavar="PASSWD_FILE", help="credential assignments; never executed")
    merge.add_argument("output", nargs="?", default=DEFAULT_INVENTORY,
                       metavar="INVENTORY", help="output (default: inventory.ini)")
    add_examples(merge,
                 "nodetools inventory import hosts.list passwd.sh --oem dell --platform hgx --gpu b300",
                 "nodetools inventory import /path/to/hosts.list /path/to/passwd.sh lab.ini --oem smc --platform nvl --gpu gb300")
    platforms = inv_sub.add_parser("platforms", help="list inventory platforms, generations and model validation",
        description="Show registered adapters and separately identified hardware-verified capabilities. No BMC access is needed.")
    platforms.add_argument("--platform", choices=("generic", "hgx", "nvl"), help="filter platform")
    platforms.add_argument("--oem", help="filter manufacturer")
    platforms.add_argument("--json", action="store_true", help="print structured support records")
    platforms.add_argument("--examples", action="store_true", help="print inventory sections for matching models")
    add_examples(platforms, "nodetools inventory platforms",
                 "nodetools inventory platforms --platform generic --examples",
                 "nodetools inventory platforms --oem hpe --json")
    show = inv_sub.add_parser("show", help="show parsed inventory")
    show.add_argument("inventory_file", nargs="?", metavar="INVENTORY",
                      help="inventory file (default: inventory.ini)")

    completion = sub.add_parser(
        "completion", help="enable Bash Tab completion",
        description="Install Bash completion once, or print the Bash script.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    completion.add_argument("action", choices=("install", "bash"),
                            help="install into ~/.profile, or print the Bash script")
    add_examples(completion, "nodetools completion install", "nodetools completion bash")

    add_examples(redfish, "nodetools redfish dump HGX390 -o hgx390.json",
                 "nodetools redfish replay hgx390.json nodepsu --details")
    add_examples(dump, "nodetools redfish dump HGX390 -o hgx390.json",
                 "nodetools redfish dump HGX390 -o hgx390.json --timeout 20 --seconds 60")
    add_examples(replay, "nodetools redfish replay hgx390.json nodepsu --details",
                 "nodetools redfish replay hgx390.json.gz nodemon --system-model KR9288-X3-A0-F0-01",
                 "nodetools redfish replay gb300.json.gz nodemacs --expect-rows 7 "
                 "--expect-path '/redfish/v1/Systems/system/BootOptions?$expand=.'",
                 "nodetools redfish replay hgx390.json.gz nodepsu --expect-rows 8 "
                 "--expect-path /redfish/v1/Chassis/1/Power")
    add_examples(inv, "nodetools inventory platforms", "nodetools inventory import hosts.list passwd.sh --oem dell --platform hgx --gpu b300", "nodetools inventory show")
    add_examples(show, "nodetools inventory show", "nodetools inventory show lab.ini")

    lst = sub.add_parser("nodelist", aliases=["list"], help="list hosts",
                         description="List selected inventory hosts as compact ranges. With no HOSTS, list all hosts.")
    _add_selection(lst)
    list_format = lst.add_mutually_exclusive_group()
    list_format.add_argument("--long", action="store_true", help="one line per host (role and BMC address)")
    list_format.add_argument("--by-group", action="store_true", help="one compact host range per inventory group")

    pg = sub.add_parser("nodeping", aliases=["ping"], help="ping BMC addresses",
                        description="Check BMC reachability over ICMP. Output reachable and unreachable host ranges.")
    _add_selection(pg)
    pg.add_argument("--jobs", type=int, default=None, help="parallel workers")
    pg.add_argument(
        "--ping-timeout", "--timeout", type=float, default=1.0, help="seconds to wait per reply"
    )
    pg.add_argument("--long", action="store_true", help="one line per host")
    _add_output_options(pg)

    alive = sub.add_parser(
        "nodealive", help="diagnose whether compute nodes are reachable",
        description="Check BMC ping, power, host ping, and SSH service. Add --slurm for scheduler state.",
    )
    alive.add_argument("noderange", nargs="?", metavar="HOSTS", help="hostlist expression")
    _add_read_opts(alive)
    alive.add_argument("--errors-only", action="store_true", help="show only degraded nodes")
    alive.add_argument("--slurm", action="store_true", help="include Slurm node state")
    alive.add_argument("--probe-timeout", type=float, default=2, help="seconds per ICMP or SSH probe (default 2)")
    alive.add_argument("--ssh-port", type=int, default=22, help="SSH port (default 22)")
    _add_output_options(alive)
    add_examples(alive, "nodealive HGX390 --timeout 20 --node-timeout 60", "nodealive 'HGX[390-394]' --slurm --json")

    for name in ("nvswhc", "nvswuphy"):
        desc = ("Check NVOS health over SSH" if name == "nvswhc" else
                "Read all ACP modes or enable, apply, save and verify UPHY")
        sw = sub.add_parser(name, help=desc, description=desc)
        _add_read_opts(sw)
        _add_output_options(sw)
        sw.add_argument("noderange", nargs="?", help="NVSwitch hostlist")
        sw.add_argument("--details", action="store_true", help="include individual checks or ports")
        sw.add_argument("--errors-only", action="store_true", help="omit healthy results")
        if name == "nvswhc":
            sw.add_argument("--check", default="all",
                            help="comma-separated version,health,app,link,uphy,env,partition,logs,rip")
            sw.add_argument("--since", default="24h", help="log window such as 30m, 24h or 2d")
        else:
            sw.add_argument("action", nargs="?", choices=("status", "enable"), default="status")
            sw.add_argument("--dry-run", action="store_true", help="preview enable without writes")
        if name == "nvswhc":
            add_examples(sw, "nvswhc switch01 --check version,health --details", "nvswhc switch01 --check logs --since 24h")
        else:
            add_examples(sw, "nvswuphy switch01 status", "nvswuphy switch01 enable --dry-run")


    for name, (role, subject) in SENSOR_COMMANDS.items():
        description = _COMMAND_HELP[subject]
        if role == "nvswitch":
            description = {
                "psu": "Read NVOS PSU telemetry, or DC input power from the tray HSC.",
                "temp": "Read NVOS platform temperatures in Celsius over SSH.",
            }[subject]
        elif subject == "fan" and role != "compute":
            description = """Read fan speeds and health for the selected devices.
  status   Read fan sensors (default).
  check    Show per-fan health.
  auto/max Request automatic or maximum speed, where supported."""
        if name == "nodepsu":
            description += """

  policy  [MODE]  Query the PSU policy on supported models.
  Use nodepsu NODE policy --help to list modes for that node.
  A mode changes one node immediately. Use --dry-run to preview.
  Record the original policy before changing it. Check policy again after the change."""
        sensor = sub.add_parser(name, help="{} {}".format(role, subject), description=description)
        _add_sensor_opts(sensor)
        _add_output_options(sensor)
        hosts = {"compute": "'HGX[390-394]'", "nvswitch": "nvsw01", "powershelf": "shelf01"}[role]
        examples = [f"{name} {hosts}"]
        if subject == "fan":
            examples.append(f"{name} {hosts} check")
            if role == "compute":
                sensor.add_argument("--details", action="store_true",
                                    help="show all fan sensors including PWM, with units and health")
                examples.append("nodefan dl380 --details")
                examples.append("nodefan HGX390 max --dry-run")
                examples.extend(["nodefan dl380 max --dry-run",
                                 "nodefan dl380 max --node-timeout 210",
                                 "nodefan dl380 auto --node-timeout 210"])
        elif subject == "psu":
            examples.append(f"{name} {hosts} --details")
        elif subject == "temp":
            examples.append(f"{name} {hosts} --summary")
        if name == "nodepsu":
            sensor.allow_abbrev = False
            sensor.add_argument("policy_mode", nargs="?", metavar="MODE", help=argparse.SUPPRESS)
            sensor.add_argument("--dry-run", action="store_true", help="preview a PSU policy change without writing")
            examples.extend(["nodepsu HGX390 --json --timeout 20 --node-timeout 60",
                             "nodepsu node01 policy"])
        add_examples(sensor, *examples)
        if subject == "fan":
            sensor.add_argument("--fan-profiles", metavar="FILE", help="use exact-model IPMI fan profiles from an INI file")
            sensor.add_argument("--dry-run", action="store_true", help="show the fan control plan without writing")
        if subject == "psu":
            sensor.add_argument(
                "--details", action="store_true",
                help="show PSU name, manufacturer, model, firmware, health and input/output watts",
            )
        if subject == "inlet":
            sensor.add_argument(
                "--target",
                type=float,
                default=None,
                help="expected inlet temperature in Celsius (default 25)",
            )
            sensor.add_argument(
                "--tolerance",
                type=float,
                default=None,
                help="allowed +/- band around the target (default 5)",
            )

    for name, (role, subject) in INFO_COMMANDS.items():
        description = _COMMAND_HELP[subject]
        if subject == "power" and role == "nvswitch":
            description = """Read NVSwitch power state or control power on supported adapters.
  status   Show power state (default).
  on/off   Turn tray power on or off, where supported.
  cycle    Power the tray off and back on, where supported."""
        if subject == "eventlog":
            hmc = "  hmc      Read HMC logs, where supported.\n" if role == "compute" else ""
            bmc = "  bmc      Read BMC logs, where supported.\n" if role != "powershelf" else ""
            description = description.format(bmc=bmc, hmc=hmc)
        info = sub.add_parser(name, help="{} {}".format(role, subject),
                              description=description, epilog=_COMMAND_HELP_EPILOG.get(subject))
        _add_info_opts(info, subject, role)
        if subject == "boot":
            info.usage = "%(prog)s [options] HOSTS {pxe,disk,bios,cdrom,clear}"
        if name == "nodepower":
            _add_output_options(info)
        hosts = {"compute": "'HGX[390-394]'", "nvswitch": "nvsw01", "powershelf": "shelf01"}[role]
        if subject == "inventory":
            examples = [f"{name} {hosts}", f"{name} {hosts} --details"]
            if role == "compute":
                examples.append("nodeinventory dgx01 --sensors")
        elif subject == "macs":
            examples = [f"{name} {hosts}", "nodemacs 'HGX[390-394]'"]
        elif subject == "bios":
            examples = ["nodebios dell01 bf3 --dry-run", "nodebios dell01 bf3", "nodebios lenovo01 bf3-status", "nodebios lenovo01 bf3 --dry-run", "nodebios lenovo01 bf3", f"{name} {hosts} status", "nodebios HGX390 pending", "nodebios node01 bf3-status", "nodebios HGX504 base", "nodebios xe9780-01 base --dry-run",
                        "nodebios xe9780-01,xe9780-02 apply --dry-run", "nodebios xe9780-01 apply --dry-run", "nodebios xe9780-01 apply", "nodebios xe9780-01 jobs",
                        "nodebios HGX002 opt --dry-run", "nodebios HGX002 opt",
                        "nodebios HGX390 opt --dry-run", "nodebios HGX390 opt",
                        "nodebios 'HGX[002-003]' opt --dry-run"]
        elif subject == "boot":
            examples = ["nodeboot HGX504 bios", "nodeboot HGX390 disk --backend ipmi",
                        "nodeboot HGX390 pxe --backend redfish",
                        "nodeboot HGX390 pxe --persistent --backend redfish",
                        "nodeboot HGX390 clear --backend redfish"]
        elif subject in ("power", "eventlog"):
            examples = [f"{name} {hosts} status"]
            if name == "nodepower":
                examples.append("nodepower dgx01 shutdown --backend redfish")
                examples.append("nodepower HGX390 status --backend ipmi")
                examples.append("nodepower 'HGX[390-443]' status --backend redfish")
        else:
            examples = [f"{name} {hosts}"]
        if name == "nodeeventlog":
            examples.extend(("nodeeventlog aivres01 alarm", "nodeeventlog compal01",
                             "nodeeventlog compal01 bmc", "nodeeventlog compal01 hmc"))
        if subject not in ("netboot", "vm"):
            add_examples(info, *examples)

    mon = sub.add_parser("nodemon", help="sample node temperature and power",
                         description="Read inlet, node and GPU watts, and fan RPM range on supported trays.\n"
                                     "Each completed node is printed immediately. The default is one CSV sample.")
    mon.add_argument("noderange", nargs="?", metavar="HOSTS", help="hostlist expression (defaults to every compute host)")
    mon.add_argument("diagnostic", nargs="?", choices=("trace", "history", "average"), help="read OEM sensors, inlet history or five-minute averages")
    _add_read_opts(mon)
    mon.add_argument("--psu-policy", dest="psu_mode", action="store_true", help="include PSU policy, health and state on supported models")
    mon.add_argument("--gpu-details", action="store_true",
                     help="include per-GPU temperature, HBM temperature and watts in JSON")
    mon.add_argument("--count", type=int, default=1, help="number of samples (default 1)")
    mon.add_argument("--interval", type=float, default=5, help="seconds between rounds (default 5)")
    _add_output_options(mon, formats=("csv", "json", "text"), default="csv")
    mon.add_argument("--psu-voltage", type=float, help="fallback PSU input voltage for watt estimates")
    mon.add_argument("--psu-power-factor", type=float, help="fallback power factor for single-phase PSU input")
    mon.add_argument("--user", default=None, help="override BMC username")
    mon.add_argument("--password", default=None, help="override BMC password")
    mon.add_argument("--ipmi-env", action="store_true", help="use IPMI_PASSWORD for IPMI")
    mon.add_argument("--no-cache", action="store_true", help="skip cached discovery profiles")

    cs = sub.add_parser(
        "nodeconsole",
        help="access the compute-node serial console",
        description="Manage IPMI Serial over LAN sessions.\n"
                    "  open      Attach to one node (default).\n"
                    "  close     Deactivate SOL sessions on the selected nodes.",
    )
    cs.add_argument(
        "noderange",
        metavar="HOSTS",
        nargs="?",
        help="nodelist expression (defaults to every compute host)",
    )
    cs.add_argument(
        "action",
        metavar="ACTION",
        nargs="?",
        default="open",
        choices=["open", "close"],
        help="open (attach one node, default) | close (deactivate many)",
    )
    _add_inventory_opt(cs)
    cs.add_argument("--group", action="append", default=[], help="select a group")
    cs.add_argument("--all", action="store_true", help="select every host")
    cs.add_argument("--jobs", type=int, default=None, help="parallel workers")
    cs.add_argument("--timeout", type=float, help="seconds for a SOL deactivation request")
    cs.add_argument("--user", default=None, help="override BMC username")
    cs.add_argument("--password", default=None, help="override BMC password")
    cs.add_argument(
        "--ipmi-env",
        action="store_true",
        help="pass the IPMI password via IPMI_PASSWORD (ipmitool -E)",
    )
    cs.add_argument("--no-cache", action="store_true", help="skip caches")
    cs.add_argument(
        "--console",
        "--interactive",
        dest="console",
        action="store_true",
        help="attached SOL session with logging/reconnect (one node)",
    )
    cs.add_argument("--ssh", action="store_true", help="open the BMC SSH serial console")
    cs.add_argument("--cipher", type=int, default=17, help="ipmitool -C cipher suite")
    cs.add_argument("--log-file", default=None, help="console log path (JSON Lines)")
    cs.add_argument("--log-dir", default="logs", help="auto-log directory")
    cs.add_argument("--no-log", action="store_true", help="do not write a console log")
    cs.add_argument(
        "--reconnect",
        dest="reconnect",
        action="store_true",
        default=None,
        help="reconnect after the SOL session drops (default for --console)",
    )
    cs.add_argument(
        "--no-reconnect",
        dest="reconnect",
        action="store_false",
        help="do not reconnect after a drop",
    )
    cs.add_argument(
        "--reconnect-attempts", type=int, default=3, help="reconnect tries (default 3)"
    )
    cs.add_argument(
        "--reconnect-delay",
        type=float,
        default=5.0,
        help="seconds between reconnect tries (default 5)",
    )

    bak = sub.add_parser(
        "bak", help="group and compare host-prefixed output",
        description="Group HOST:OUTPUT lines, show differences, and summarize recognized fields.",
    )
    bak.add_argument("file", nargs="?", default="-", metavar="FILE",
                     help="input file (default: read stdin)")
    mode = bak.add_mutually_exclusive_group()
    mode.add_argument("-c", "--collect", dest="bak_mode", action="store_const", const="collect",
                      help="merge hosts with identical output")
    mode.add_argument("-C", "--collect-similar", dest="bak_mode", action="store_const", const="similar",
                      help="mark changes in similar lines with [DIFF1], [DIFF2], then compare with the largest group")
    bak.add_argument("--key-value", action="store_true",
                     help="force field comparison for HOST:KEY=VALUE or HOST:KEY VALUE")

    sc = sub.add_parser(
        "scan", help="probe and cache a Redfish resource map",
        description="Discover Redfish resource paths and cache them per machine type. Re-run to refresh."
    )
    _add_selection(sc)
    sc.add_argument("--jobs", type=int, default=None, help="parallel workers")
    add_timeout_options(sc)
    sc.add_argument("--user", default=None, help="override BMC username")
    sc.add_argument("--password", default=None, help="override BMC password")
    sc.add_argument(
        "--clear", action="store_true", help="delete cached maps instead of writing"
    )
    add_examples(lst, "nodelist --by-group", "nodelist --by-group --group SMC-L1POD2",
                 "nodelist 'HGX[390-394]' --long")
    add_examples(pg, "nodeping 'HGX[390-394]'", "nodeping HGX390 --long --timeout 3", "nodeping HGX390 --json")
    mon.description = (mon.description or "") + "\nUnavailable monitor readings are NA without extra missing-value messages."
    add_examples(mon, "nodemon 'HGX[390-394]'", "nodemon HGX390 --count 3 --interval 5 --timeout 20")
    add_examples(cs, "nodeconsole HGX390 open", "nodeconsole HGX390 open --console",
                 "nodeconsole HGX390 close --timeout 20")
    cs.epilog += (
        "\n\nSupermicro HGX609 SSH SOL\n"
        "  nodeconsole HGX609 --ssh --console\n"
        "At the ATEN SMASH-CLP -> prompt, enter start /system1/sol1.\n"
        "Press Ctrl-] to detach."
    )
    add_examples(bak, "nodepower 'HGX[390-394]' status | nodetools bak -c",
                 "nodetools bak -C bios.txt", "nodetools bak --key-value bios.txt")
    add_examples(sc, "nodetools scan HGX390 --timeout 10 --node-timeout 90")
    return parser


def parse_args(argv=None):
    parser = build_parser()
    args, extras = parser.parse_known_args(argv)
    if extras:
        parser.error("unrecognized arguments: " + " ".join(extras))
    return args


__all__ = [
    "build_parser",
    "parse_args",
    "normalize_command",
    "SENSOR_COMMANDS",
    "INFO_COMMANDS",
    "NODE_PROGRAMS",
    "DEFAULT_INVENTORY",
    "DEFAULT_JOBS",
    "DEFAULT_TIMEOUT",
]
