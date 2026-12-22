"""Independent DGXB300 port correspondence checks for CLI and archive replay."""
import gzip
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from nodetools_runtime.errors import TransportError
from nodetools_runtime.oem.vendors.nvidia.hgx.dgx_b300 import DgxB300

ROOT = Path(__file__).resolve().parents[1]
HOST = "/redfish/v1/Systems/DGX/EthernetInterfaces"
BMC = "/redfish/v1/Managers/BMC/EthernetInterfaces"


def fixture():
    archive, = (ROOT / "docs/hardware/nvidia/hgx/dgx-b300/redfish-archives").glob("*.gz")
    data = json.loads(gzip.decompress(archive.read_bytes()))["resources"]
    return data, SimpleNamespace(name="dgx", vars={}, redfish=SimpleNamespace(get=lambda p: data[p]["body"]))


def test_paged_addresses_preserve_empty_zero_down_and_repeated_functions():
    data, device = fixture()
    page = data[HOST + "?$expand=."]["body"]
    first = page["Members"][0]
    more = [dict(first, Id="Extra" + str(i), MACAddress=addr,
                 **{"@odata.id": HOST + "/Extra" + str(i)})
            for i, addr in enumerate(["", "00:00:00:00:00:00", first["MACAddress"]])]
    page["Members@odata.count"] = 9
    page["Members@odata.nextLink"] = HOST + "?$skip=6"
    data[page["Members@odata.nextLink"]] = {"body": {"Members": more}}
    lines = DgxB300().macs(device, None)
    assert len(lines) == 11
    assert [x.split("\t")[1] for x in lines[6:9]] == [x["MACAddress"] for x in more]
    assert lines[0].startswith("dgx: " + first["Id"] + "\t")


def test_default_reads_only_ethernet_and_preserves_bf3_links_offline():
    data, device = fixture()
    paths = []
    def read(path):
        paths.append(path)
        return data[path]["body"]
    device.redfish.get = read
    lines = DgxB300().macs(device, None)
    assert paths == [HOST + "?$expand=.", BMC + "?$expand=."]
    assert len(lines) == 8
    hosts = data[paths[0]]["body"]["Members"]
    slots = []
    for h in hosts[1:5]:
        uri = h["Links"]["NetworkDeviceFunction"]["@odata.id"]
        members = data[uri.rsplit("/", 1)[0] + "?$expand=."]["body"]["Members"]
        f, = [x for x in members if x["@odata.id"] == uri]
        assert f["Ethernet"]["MACAddress"] == h["MACAddress"]
        pci = data[f["Links"]["PCIeFunction"]["@odata.id"]]["body"]
        assert pci["DeviceId"] == "0xA2DC"
        slots.append((uri.split("/")[-3], pci["FunctionId"]))
    assert slots == [("DevType7_NIC4", 0), ("DevType7_NIC4", 1),
                     ("DevType7_NIC9", 0), ("DevType7_NIC9", 1)]


def test_unrelated_interface_uri_is_rejected():
    data, device = fixture()
    data[HOST + "?$expand=."]["body"]["Members"][0]["@odata.id"] = "/redfish/v1/Systems/DGX"
    with pytest.raises(TransportError, match="Ethernet"):
        DgxB300().macs(device, None)
