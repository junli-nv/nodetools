"""Read-only media-server checks and evidence-based return-route suggestions."""

import ipaddress
import json
import math
import os
import re
import shlex
import signal
import socket
import subprocess
import tempfile
import time
from urllib.parse import urlsplit, urlunsplit

import requests
from urllib3.exceptions import HTTPError

from nodetools_runtime.core.diagnostics import debug
from nodetools_runtime.errors import NodetoolsError


def safe_url(value):
    p = urlsplit(value)
    return urlunsplit((p.scheme, p.netloc.rsplit("@", 1)[-1], p.path,
                       "<redacted>" if p.query else "", ""))


def safe_line(value):
    return re.sub(r"(?:https?|smb|cifs|nfs)://[^\s\"<>]+",
                  lambda m: safe_url(m.group()), str(value))


class Context:
    def __init__(self, device, options):
        self.options = options
        self.deadline = (getattr(device.redfish, "_deadline", None)
                         or time.monotonic() + options.node_timeout)
        self.lines = []
        self.failed = False

    def remaining(self):
        seconds = self.deadline - time.monotonic()
        if seconds <= 0:
            raise NodetoolsError("media diagnosis exhausted the node time budget")
        return seconds

    def note(self, text, failed=False):
        self.lines.append(text)
        self.failed |= failed

    def run(self, *args):
        debug(self.options.debug, "media-network", shlex.join(args))
        try:
            return subprocess.run(args, capture_output=True, text=True,
                                  timeout=min(self.options.timeout, self.remaining()))
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise NodetoolsError("cannot run {}: {}".format(args[0], type(exc).__name__)) from None

    def data(self, *args):
        r = self.run(*args)
        if r.returncode:
            raise NodetoolsError("{} failed: {}".format(shlex.join(args), r.stderr.strip()))
        try:
            return json.loads(r.stdout)
        except ValueError:
            raise NodetoolsError("invalid JSON from " + args[0]) from None


def http_probe(ctx, image):
    ctx.note("Probe origin: this CLI host; this does not prove BMC-to-server reachability.")
    with requests.Session() as session:
        session.trust_env = False
        user = getattr(ctx.options, "vm_user", None)
        password = getattr(ctx.options, "vm_password", None)
        auth = (user, password) if user is not None else None
        try:
            with session.get(image, headers={"Range": "bytes=32768-34815",
                                             "Accept-Encoding": "identity"},
                             auth=auth, stream=True, allow_redirects=False,
                             timeout=min(ctx.options.timeout, ctx.remaining())) as r:
                debug(ctx.options.debug, "media-network", "HTTP status={}".format(r.status_code))
                if r.status_code != 206:
                    detail = ("Range ignored" if r.status_code == 200 else
                              "redirect not followed" if 300 <= r.status_code < 400 else
                              "request failed")
                    ctx.note("HTTP {}: {}; check the media service.".format(r.status_code, detail), True)
                    return
                content_range = r.headers.get("Content-Range", "")
                sample = r.raw.read(2049, decode_content=True)
                match = re.fullmatch(r"bytes 32768-34815/([0-9]+)", content_range)
                valid = bool(match and int(match[1]) > 34815 and len(sample) == 2048)
                ctx.note("HTTP Range: {} ({})".format("PASS" if valid else "FAIL", content_range), not valid)
                ctx.note("ISO9660 descriptor: " + ("present" if sample[1:6] == b"CD001" else
                                                 "not identified; image format is not verified"))
        except (requests.RequestException, HTTPError) as exc:
            ctx.note("HTTP probe failed: {}; credentials and URL query omitted.".format(
                type(exc).__name__), True)


def observed_connections(text, server, port):
    found = set()
    pattern = r"\s(\S+)\s+In\s+IP6?\s+(\S+)\s+>\s+(\S+):\s+Flags\s+\[S\]"
    for match in re.finditer(pattern, text):
        interface, source, destination = match.groups()
        try:
            remote, remote_port = source.rsplit(".", 1)
            local, local_port = destination.rsplit(".", 1)
            if (ipaddress.ip_address(local) == ipaddress.ip_address(server)
                    and int(local_port) == port and 0 < int(remote_port) <= 65535):
                found.add((str(ipaddress.ip_address(remote)), interface))
        except ValueError:
            continue
    return sorted(found)


def capture_connections(ctx, server, port, seconds):
    import sys
    if ctx.remaining() < seconds + 2:
        raise NodetoolsError("capture exceeds remaining node budget; shorten --capture or set --node-timeout")
    expression = "dst host {} and tcp dst port {}".format(server, port)
    args = ["tcpdump", "-i", "any", "-nn", "-tttt", "-l", "-s", "96",
            "-c", "200", expression]
    debug(ctx.options.debug, "media-network", shlex.join(args))
    with tempfile.TemporaryFile(mode="w+") as out, tempfile.TemporaryFile(mode="w+") as err:
        try:
            proc = subprocess.Popen(args, stdout=out, stderr=err, text=True,
                                    env=dict(os.environ, LC_ALL="C"))
        except OSError as exc:
            raise NodetoolsError("tcpdump unavailable: " + type(exc).__name__) from None
        early = False
        try:
            ready_by = time.monotonic() + 1
            while b"listening on" not in os.pread(err.fileno(), 8192, 0):
                if proc.poll() is not None or time.monotonic() >= ready_by:
                    raise NodetoolsError("tcpdump did not become ready; check capture privileges and tools")
                time.sleep(0.02)
            print("nodevm: observing TCP connections for {}s; trigger ONE authorized BMC mount "
                  "separately. This command does not mount media.".format(seconds),
                  file=sys.stderr, flush=True)
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                if proc.poll() is not None:
                    early = True
                    break
                time.sleep(min(0.1, max(0, end - time.monotonic())))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise NodetoolsError("tcpdump did not stop cleanly") from None
        out.seek(0)
        err.seek(0)
        text, errors = out.read(), err.read()
        if proc.returncode not in (0, -signal.SIGINT):
            raise NodetoolsError("tcpdump failed: " + errors.strip())
        dropped = re.search(r"(\d+) packets dropped by kernel", errors)
        if early or (dropped and int(dropped[1])):
            raise NodetoolsError("capture incomplete (packet limit, early exit or dropped packets); no route advice")
        found = observed_connections(text, server, port)
        for client, interface in found:
            ctx.note("Observed incoming TCP SYN: source={} interface={}; confirm this candidate "
                     "belongs to the BMC test (NAT may change its IP).".format(client, interface))
        if not found:
            ctx.note("No incoming TCP SYN observed; BMC reachability remains unverified. "
                     "Check the mount task, upstream network and server-side capture.", True)
        return found


def local_addresses(interfaces):
    result = {}
    for interface in interfaces:
        for address in interface.get("addr_info", []):
            if address.get("family") not in ("inet", "inet6"):
                continue
            item = ipaddress.ip_interface("{}/{}".format(address["local"], address["prefixlen"]))
            result[str(item.ip)] = (interface, item.network)
    return result


def route_command(server, client, port):
    family = "-4" if ipaddress.ip_address(server).version == 4 else "-6"
    return ["ip", family, "-j", "route", "get", client, "from", server,
            "ipproto", "tcp", "sport", str(port)]


def route_advice(server, client, ingress, gateway, interfaces, routes, rules, port):
    """Return commands only after validating local topology and unused identifiers."""
    local = local_addresses(interfaces)
    source, target = ipaddress.ip_address(server), ipaddress.ip_address(client)
    if source.version != target.version or server not in local:
        raise NodetoolsError("route advice needs a local server IP and a same-family client IP")
    matches = [d for d in interfaces if d.get("ifname") == ingress]
    if (not re.fullmatch(r"[A-Za-z0-9_.:@-]{1,15}", ingress) or len(matches) != 1
            or "UP" not in matches[0].get("flags", [])):
        raise NodetoolsError("observed ingress interface is missing or down")
    networks = [network for _, (d, network) in local.items()
                if d.get("ifname") == ingress and network.version == target.version]
    via = None
    if not any(target in n for n in networks):
        candidates = {d["gateway"] for d in routes
                      if d.get("dev") == ingress and d.get("gateway")}
        if gateway:
            candidates = {gateway}
        if len(candidates) != 1:
            raise NodetoolsError("ingress gateway is ambiguous or absent; confirm it and use --gateway")
        via = ipaddress.ip_address(next(iter(candidates)))
        if (via.version != target.version or str(via) in local or via.is_unspecified
                or via.is_multicast or not any(via in n for n in networks)):
            raise NodetoolsError("gateway is not a directly connected next hop on the ingress interface")
    priorities = {int(d["priority"]) for d in rules if d.get("priority") is not None}
    positive = [p for p in priorities if p > 0]
    priority = min(positive or [32766]) - 1
    if priority <= 0 or priority in priorities:
        raise NodetoolsError("existing rule priorities require manual policy review")
    tables = set()
    for d in routes + rules:
        value = str(d.get("table", "main"))
        if value.isdigit():
            tables.add(int(value))
        elif value not in ("local", "main", "default", "unspec"):
            raise NodetoolsError("named routing tables require manual table-ID review")
    table = next((n for n in range(10000, 11000) if n not in tables), None)
    if table is None:
        raise NodetoolsError("no unused suggestion table ID found")
    family = "-4" if source.version == 4 else "-6"
    bits = str(source.max_prefixlen)
    prefix = client + "/" + bits
    route = ["ip", family, "route", "add", "table", str(table), prefix]
    if via is not None:
        route += ["via", str(via)]
    route += ["dev", ingress]
    if via is not None:
        route += ["onlink"]
    rule = ["ip", family, "rule", "add", "pref", str(priority), "from",
            server + "/" + bits, "to", prefix, "ipproto", "tcp", "sport",
            str(port), "table", str(table)]
    undo_rule, undo_route = list(rule), list(route)
    undo_rule[3] = undo_route[3] = "del"
    verify = route_command(server, client, port)
    verify.remove("-j")
    return [
        "Suggestions only; nothing below was executed. Confirm the observed source belongs to "
        "the BMC, the gateway is intended, and IDs remain unused before applying as root.",
        "Temporary route: " + shlex.join(route),
        "Temporary rule: " + shlex.join(rule),
        "Verify return path: " + shlex.join(verify),
        "Then repeat an authorized mount and check its final task and inserted state; "
        "route symmetry alone does not prove successful image retrieval.",
        "Rollback rule: " + shlex.join(undo_rule),
        "Rollback route: " + shlex.join(undo_route),
        "No default route, firewall, or persistent configuration change is proposed.",
    ]


def validate(options):
    capture = getattr(options, "vm_capture", None)
    client = getattr(options, "vm_client_ip", None)
    ingress = getattr(options, "vm_ingress", None)
    gateway = getattr(options, "vm_gateway", None)
    if capture is not None and (not math.isfinite(capture) or not 0 < capture <= 60):
        raise NodetoolsError("--capture must be greater than 0 and at most 60 seconds")
    if bool(client) != bool(ingress):
        raise NodetoolsError("--client-ip and --ingress must be supplied together from server-side observations")
    if capture is not None and client:
        raise NodetoolsError("use --capture or the observed --client-ip/--ingress pair")
    if gateway and not (capture is not None or client):
        raise NodetoolsError("--gateway requires --capture or an observed client/interface pair")
    for value in (client, gateway):
        if value:
            try:
                address = ipaddress.ip_address(value)
                if address.is_unspecified or address.is_multicast or "%" in value:
                    raise ValueError
            except ValueError:
                raise NodetoolsError("client and gateway must be unicast IP literals without zone IDs") from None
    if ingress and not re.fullmatch(r"[A-Za-z0-9_.:@-]{1,15}", ingress):
        raise NodetoolsError("invalid --ingress interface name")


def network_checks(ctx, parsed):
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        resolved = sorted({str(ipaddress.ip_address(item[4][0]))
                           for item in socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)})
    except (OSError, ValueError):
        raise NodetoolsError("cannot resolve the media-server hostname") from None
    interfaces = ctx.data("ip", "-j", "address", "show")
    local = local_addresses(interfaces)
    ctx.note("Media-server addresses: " + ", ".join(resolved))
    if len(resolved) != 1 or resolved[0] not in local:
        ctx.note("Server-side routing NOT CHECKED: URL is remote or resolves ambiguously. "
                 "Run diagnose on the media server, using an unambiguous server IP. "
                 "Do not infer its routing from this CLI host.", True)
        return
    server = resolved[0]
    ctx.note("Media server is local; interfaces: " + ", ".join(sorted(
        "{}={}".format(ip, entry[0]["ifname"]) for ip, entry in local.items())))
    listeners = ctx.run("ss", "-H", "-ltn", "sport", "=", ":" + str(port))
    ctx.note("TCP listener: " + (listeners.stdout.strip() if listeners.returncode == 0 else
                                "NOT CHECKED: ss failed"))
    family = "-4" if ipaddress.ip_address(server).version == 4 else "-6"
    routes = ctx.data("ip", family, "-j", "route", "show", "table", "all")
    rules = ctx.data("ip", family, "-j", "rule", "show")
    client = getattr(ctx.options, "vm_client_ip", None)
    ingress = getattr(ctx.options, "vm_ingress", None)
    seconds = getattr(ctx.options, "vm_capture", None)
    if seconds is not None:
        candidates = capture_connections(ctx, server, port, seconds)
        if len(candidates) != 1:
            if len(candidates) > 1:
                ctx.note("Multiple source/interface candidates; identify the BMC connection, "
                         "then use --client-ip and --ingress. No route change suggested.", True)
            return
        client, ingress = candidates[0]
    elif client:
        ctx.note("Connection evidence: user-supplied source={} ingress={}; "
                 "not independently attributed to this BMC.".format(client, ingress))
    else:
        ctx.note("Actual BMC connection source/ingress UNKNOWN; NAT may change the source. "
                 "Use --capture SECONDS while separately triggering an authorized mount, "
                 "or supply observed --client-ip IP --ingress INTERFACE. No route advice inferred.")
        return
    current = ctx.data(*route_command(server, client, port))
    if len(current) != 1 or not current[0].get("dev"):
        raise NodetoolsError("kernel did not return one usable reply route")
    reply = current[0]
    ctx.note("Reply route for TCP source port {}: interface={} gateway={}".format(
        port, reply["dev"], reply.get("gateway", "direct")))
    ctx.note("Firewall NOT VERIFIED: inspect nft/iptables rules. For IPv4 also inspect "
             "net.ipv4.conf.all.rp_filter and net.ipv4.conf.{}.rp_filter.".format(ingress))
    if reply["dev"] == ingress:
        ctx.note("Ingress and reply interfaces match. This alone does not prove BMC image retrieval.")
        return
    ctx.note("Potential asymmetric return path: ingress={} reply={}. "
             "Asymmetry is not proof of failure; verify by an authorized temporary test.".format(
                 ingress, reply["dev"]), True)
    for line in route_advice(server, client, ingress, getattr(ctx.options, "vm_gateway", None),
                             interfaces, routes, rules, port):
        ctx.note(line)


def diagnose(device, options):
    from nodetools_runtime.subjects.vm import DiagnosticReport, image_source
    image, parsed = image_source(options, "http", "https")
    validate(options)
    ctx = Context(device, options)
    ctx.note("Media diagnosis is read-only; no mount, eject, route or firewall changes.")
    ctx.note("Image: " + safe_url(image))
    try:
        status = list(device.odm.vm(device, "status", options))
        ctx.lines.extend(safe_line(line) for line in status)
        if not status or getattr(device.redfish, "read_error", None) is not None:
            ctx.note("BMC did not return a complete usable media status.", True)
    except NodetoolsError as exc:
        ctx.note("BMC media status failed: " + safe_line(exc), True)
    ctx.note("BMC image retrieval and host optical-device visibility are NOT VERIFIED by this "
             "read-only command. Inspect final mount tasks with nodetask " + device.name + ".")
    try:
        http_probe(ctx, image)
    except (NodetoolsError, OSError, ValueError) as exc:
        ctx.note("HTTP check incomplete: " + type(exc).__name__, True)
    try:
        network_checks(ctx, parsed)
    except (NodetoolsError, OSError, ValueError) as exc:
        ctx.note("Network check incomplete: " + safe_line(exc), True)
    prefix = device.name + ": "
    return DiagnosticReport([line if line.startswith(prefix) else prefix + line
                             for line in ctx.lines], ctx.failed)
