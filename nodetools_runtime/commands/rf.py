"""Read one Redfish resource for a Shell pipeline."""
import argparse
import json
import os
import sys
from urllib.parse import unquote, urlsplit

from nodetools_runtime.audit import redfish_snapshot
from nodetools_runtime.commands.context import Options, _apply_defaults, _inventory_path
from nodetools_runtime.core import runtime
from nodetools_runtime.core.inventory import Inventory
from nodetools_runtime.errors import NodetoolsError
from nodetools_runtime.transport.redfish import Redfish

ROOT = "/redfish/v1"


def parser(zh):
    def tr(en, cn):
        return cn if zh else en

    class Formatter(argparse.RawDescriptionHelpFormatter):
        def add_usage(self, usage, actions, groups, prefix=None):
            super().add_usage(usage, actions, groups, "用法：" if zh else prefix)

    p = argparse.ArgumentParser(
        prog="rf", add_help=False, allow_abbrev=False,
        formatter_class=Formatter,
        description=tr("Read one Redfish resource as JSON. For direct GET, export ",
                       "读取一个 Redfish 资源并输出 JSON。直连请导出环境变量 ") +
        "bmc_ip, bmc_username, bmc_password.",
        epilog=tr("Examples", "示例") + """
  ./rf
  ./rf Chassis
  ./rf -n smc01 /redfish/v1/Chassis/1/Power
  ./rf -f snapshot.json.gz Chassis/1/Power | jq '.PowerSupplies[]'""")
    if zh:
        p._positionals.title = "位置参数"
        p._optionals.title = "选项"
        p.usage = "rf [-n NODE | -f FILE] [PATH] [-x]"
    p.add_argument("path", nargs="?", default="", help=tr(
        "Relative or full Redfish path (default /redfish/v1)", "相对或完整路径，默认 /redfish/v1"))
    source = p.add_mutually_exclusive_group()
    source.add_argument("-n", "--node", help=tr("One inventory node", "清单中的单个节点"))
    source.add_argument("-f", "--file", help=tr("Offline snapshot (.json or .json.gz)", "离线快照 (.json 或 .json.gz)"))
    p.add_argument("-x", "--debug", action="store_true", help=tr(
        "Trace to stderr (terminal curl includes password)", "调试写入 stderr，终端 curl 含密码"))
    p.add_argument("-h", "--help", "--help-full", "--help-zh", "--help-full-zh",
                   action="help", help=tr("Show help", "显示帮助"))
    p.set_defaults(jobs=None, timeout=None)
    return p


def resource(value):
    uri = urlsplit(value)
    path = uri.path
    if not path.startswith("/"):
        path = ROOT + ("/" + path if path else "")
    decoded = unquote(path)
    if (uri.netloc or uri.scheme or "#" in value or value.startswith("//")
            or (path != ROOT and not path.startswith(ROOT + "/"))
            or "\\" in decoded or any(s in (".", "..") for s in decoded.split("/"))):
        raise NodetoolsError("expected a relative path or /redfish/v1 path")
    return path + ("?" + uri.query if uri.query else "")


def client(args):
    if args.file is not None:
        return redfish_snapshot.Replay(redfish_snapshot.load(args.file))
    if args.node is not None:
        inv = Inventory.from_file(_inventory_path(None))
        host = inv.get(args.node)
        if not host or not host.address:
            raise NodetoolsError("select one inventory node with a BMC address")
        options = Options(args)
        _apply_defaults(options, inv, args)
        return runtime.build_device(host, options, load_profile=False).redfish
    address, user, password = (os.getenv(k) for k in ("bmc_ip", "bmc_username", "bmc_password"))
    if not (address and user and password):
        raise NodetoolsError("export bmc_ip, bmc_username and bmc_password")
    if any(c in address for c in "/\\@?#") or any(c.isspace() for c in address):
        raise NodetoolsError("bmc_ip must be a host address")
    conn = Redfish(address, user, password)
    if args.debug:
        conn.debug_label = address
    return conn


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = parser(any(a.endswith("-zh") for a in argv)).parse_args(argv)
    try:
        path = resource(args.path)
        conn = client(args)
        try:
            status, body = conn.get_raw(path, follow_redirects=False)
            if args.file is not None:
                if args.debug:
                    print(f"snapshot GET {path} status={status}", file=sys.stderr)
                if conn.missing:
                    raise NodetoolsError(f"resource missing from snapshot: {path}")
            if status is None:
                raise NodetoolsError(f"GET failed: {path}")
            if not 200 <= status < 300:
                raise NodetoolsError(f"HTTP {status} for {path}")
            if not isinstance(body, (dict, list)):
                raise NodetoolsError("expected a Redfish JSON object or array")
            print(json.dumps(body, ensure_ascii=False, allow_nan=False))
        finally:
            conn.close()
    except (NodetoolsError, OSError, ValueError) as exc:
        print(f"rf: {exc}", file=sys.stderr)
        return 1
    return 0
