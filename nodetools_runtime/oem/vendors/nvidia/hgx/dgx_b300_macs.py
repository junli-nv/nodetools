"""DGXB300 network inventory. Join by Redfish links, never by MAC or list position."""
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from types import SimpleNamespace

from nodetools_runtime.errors import TransportError
from nodetools_runtime.oem.base import _jq_r
from nodetools_runtime.subjects import common
from nodetools_runtime.transport.collections import collection_members

BASE = "/redfish/v1/Chassis/DGX"
ADAPTERS = BASE + "/NetworkAdapters"
# PCI vendor/device pairs checked against hwdata pci.ids on 2026-12-22.
MODELS = {("0x15b3", "0xa2dc"): "BlueField-3", ("0x15b3", "0x1021"): "ConnectX-7",
          ("0x15b3", "0x1023"): "ConnectX-8", ("0x8086", "0x1533"): "I210"}
PCI = re.compile(BASE + r"/PCIeDevices/([0-9a-fA-F]{2})_([0-9a-fA-F]{2})_([0-9a-fA-F]{2})/PCIeFunctions/[\w-]+")


def _link(row, key):
    return ((row.get("Links") or {}).get(key) or {}).get("@odata.id")


def _get(rf, path):
    return common.resource(SimpleNamespace(redfish=rf), path, required=True)


def _members(rf, path):
    query = path + "?$expand=."
    first = rf.get(query)
    if not isinstance(first, dict) or not isinstance(first.get("Members"), list):
        query = path
        first = _get(rf, path)
    result = []
    for row in collection_members(query, lambda p: _get(rf, p), first=first):
        uri = row.get("@odata.id")
        if not isinstance(uri, str) or not re.fullmatch(re.escape(path) + r"/[\w-]+", uri):
            raise TransportError("unexpected network member at " + path)
        if not row.get("Id") or (path.endswith("/EthernetInterfaces") and
                ("PermanentMACAddress" if "/Managers/" in path else "MACAddress") not in row):
            row = _get(rf, uri)
        if not row.get("Id") or row.get("@odata.id", uri) != uri:
            raise TransportError("mismatched network member at " + uri)
        result.append({"@odata.id": uri, **row})
    return result


def _batch(rf, paths, reader):
    fork = getattr(rf, "fork", None)
    if not fork or len(paths) < 2:
        return {path: reader(rf, path) for path in paths}

    def chunk(keys):
        with closing(fork()) as connection:
            return {path: reader(connection, path) for path in keys}

    workers = min(3, len(paths))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return {k: v for group in pool.map(chunk, [paths[i::workers] for i in range(workers)])
                for k, v in group.items()}


def _pci(rf, path):
    match = PCI.fullmatch(path)
    if not match:
        raise TransportError("unexpected DGX PCIe function link")
    item = _get(rf, path)
    if item.get("@odata.id") != path:
        raise TransportError("mismatched PCIe function at " + path)
    vendor, product = (str(item.get(k, "")).lower() for k in ("VendorId", "DeviceId"))
    model = MODELS.get((vendor, product), item.get("Model"))
    bdf = None
    function = item.get("FunctionId")
    if type(function) is int and 0 <= function <= 7:
        bdf = "%s:%s:%s.%d" % (match.groups() + (function,))
    return model, bdf


def _ports(rf):
    cards = _members(rf, ADAPTERS)
    paths = []
    for card in cards:
        for name in ("Ports", "NetworkDeviceFunctions"):
            path = card["@odata.id"] + "/" + name
            if (card.get(name) or {}).get("@odata.id") != path:
                raise TransportError("missing or mismatched collection " + path)
            paths.append(path)
    data = _batch(rf, paths, _members)
    pairs = []
    for card in cards:
        base = card["@odata.id"]
        functions = data[base + "/NetworkDeviceFunctions"]
        for port in data[base + "/Ports"]:
            linked = [f for f in functions if _link(f, "PhysicalNetworkPortAssignment") == port["@odata.id"]]
            for function in linked or [{}]:
                pairs.append((card, port, function))
        ports = {p["@odata.id"] for p in data[base + "/Ports"]}
        for function in functions:
            if _link(function, "PhysicalNetworkPortAssignment") not in ports:
                pairs.append((card, {}, function))
    pci = _batch(rf, [path for _, _, f in pairs for path in [_link(f, "PCIeFunction")] if path], _pci)
    return [(card, port, f, pci.get(_link(f, "PCIeFunction"), (None, None))) for card, port, f in pairs]


def _format(values, **details):
    fields = [_jq_r(v) for v in values]
    fields.extend(k + "=" + ("NA" if v is None else _jq_r(v)) for k, v in details.items())
    return "\t".join(fields)


def _line(host, pair):
    card, port, function, (model, bdf) = pair
    eth = function.get("Ethernet") or {}
    if host:
        values = [host.get(k) for k in ("Id", "MACAddress", "UefiDevicePath")]
        source = "Virtual" if host["Id"].startswith("Virtual") else "Host"
    else:
        address = eth.get("MACAddress")
        values = [port.get("Id") or function["Id"], "NA" if address is None else address, "NA"]
        source = "Port"
    return _format(values, Source=source, NIC=card.get("Id"), Model=model or card.get("Model"),
                   Port=port.get("Id"), Function=function.get("Id"), BDF=bdf,
                   Type=function.get("NetDevFuncType") or port.get("PortProtocol"),
                   Link=host.get("LinkStatus") or port.get("LinkStatus"),
                   Mbps=host.get("SpeedMbps"), Gbps=port.get("CurrentSpeedGbps"),
                   FunctionMAC=eth.get("MACAddress"),
                   PermanentMAC=eth.get("PermanentMACAddress", host.get("PermanentMACAddress")))


def inventory(device):
    rf = device.redfish
    hosts = _members(rf, "/redfish/v1/Systems/DGX/EthernetInterfaces")
    managers = _members(rf, "/redfish/v1/Managers/BMC/EthernetInterfaces")
    # Older interface-only layouts expose no function links.
    if hosts and not any(_link(h, "NetworkDeviceFunction") for h in hosts):
        return ([_format([h.get(k) for k in ("Id", "MACAddress", "UefiDevicePath")]) for h in hosts]
                + [_format([m["Id"], m.get("PermanentMACAddress")]) for m in managers])
    pairs = _ports(rf)
    by_uri = {p[2]["@odata.id"]: p for p in pairs if p[2]}
    linked = set()
    lines = []
    for host in hosts:
        uri = _link(host, "NetworkDeviceFunction")
        if uri and uri not in by_uri:
            raise TransportError("unresolved network function for " + host["Id"])
        linked.add(uri)
        lines.append(_line(host, by_uri.get(uri, ({}, {}, {}, (None, None)))))
    for row in managers:
        lines.append(_format([row["Id"], row.get("PermanentMACAddress")], Source="BMC",
                             Link=row.get("LinkStatus"), Mbps=row.get("SpeedMbps"),
                             MAC=row.get("MACAddress")))
    for pair in pairs:
        if not pair[2] or pair[2]["@odata.id"] not in linked:
            lines.append(_line({}, pair))
    return lines
