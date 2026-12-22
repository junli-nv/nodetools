"""Independent DGXB300 port correspondence checks for CLI and archive replay."""
import gzip
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from nodetools_runtime.errors import TransportError
from nodetools_runtime.oem.vendors.nvidia.hgx import dgx_b300_macs as macs

ROOT = Path(__file__).resolve().parents[1]
BASE = "/redfish/v1/Chassis/DGX/NetworkAdapters"
HOST = "/redfish/v1/Systems/DGX/EthernetInterfaces"
BMC = "/redfish/v1/Managers/BMC/EthernetInterfaces"


def check_ports(lines, resources):
    def rows(path):
        return resources[path + "?$expand=."]["body"]["Members"]

    assert len(lines) == 20
    cards = rows(BASE)
    assert len(cards) == 13
    functions = [f for a in cards for f in rows(a["@odata.id"] + "/NetworkDeviceFunctions")]
    ports = [p for a in cards for p in rows(a["@odata.id"] + "/Ports")]
    assert len(ports) == len(functions) == 18
    hosts = rows(HOST)
    order = [h["Links"]["NetworkDeviceFunction"]["@odata.id"] for h in hosts]
    order += [f["@odata.id"] for f in functions if f.get("NetDevFuncType") == "InfiniBand"]
    assert len(set(order)) == 18
    for i, uri in enumerate(order):
        f, = [x for x in functions if x["@odata.id"] == uri]
        port_uri = f["Links"]["PhysicalNetworkPortAssignment"]["@odata.id"]
        port, = [p for p in ports if p["@odata.id"] == port_uri]
        path = f["Links"]["PCIeFunction"]["@odata.id"]
        pci = resources[path]["body"]
        bdf = path.split("/")[-3].replace("_", ":") + "." + str(pci["FunctionId"])
        cells = lines[i if i < 6 else i + 2].split("\t")
        extra = dict(field.split("=", 1) for field in cells[3:])
        assert extra["BDF"] == bdf
        assert extra["NIC"] == uri.split("/")[-3]
        assert extra["Port"] == port["Id"] and extra["Function"] == f["Id"]
        model = {"0x1533": "I210", "0xA2DC": "BlueField-3", "0x1021": "ConnectX-7",
                 "0x1023": "ConnectX-8", "0x0014": "NA"}[pci["DeviceId"]]
        assert extra["Model"] == model
        if i < 6:
            h = hosts[i]
            assert cells[:3] == [h["Id"], h["MACAddress"], h["UefiDevicePath"]]
            assert cells[1] == f["Ethernet"]["MACAddress"]
            assert extra["Source"] == ("Virtual" if i == 5 else "Host")
            assert extra["Link"] == h["LinkStatus"]
        else:
            assert extra["Type"] == "InfiniBand" and extra["Source"] == "Port"
            assert cells[:3] == [port["Id"], "NA", "NA"]
    for line, row in zip(lines[6:8], rows(BMC)):
        assert line.split("\t")[:3] == [row["Id"], row["PermanentMACAddress"], "Source=BMC"]


def fixture():
    archive, = (ROOT / "docs/hardware/nvidia/hgx/dgx-b300/redfish-archives").glob("*.gz")
    data = json.loads(gzip.decompress(archive.read_bytes()))["resources"]
    return data, SimpleNamespace(redfish=SimpleNamespace(get=lambda p: data[p]["body"]))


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
    lines = macs.inventory(device)
    assert len(lines) == 23
    assert [x.split("\t")[1] for x in lines[6:9]] == [x["MACAddress"] for x in more]
    assert all("Link=LinkDown" in x for x in lines[6:9])


def test_invalid_pci_target_is_rejected():
    data, device = fixture()
    row = data[BASE + "/DevType7_NIC0/NetworkDeviceFunctions?$expand=."]["body"]["Members"][0]
    row["Links"]["PCIeFunction"]["@odata.id"] = "/redfish/v1/Systems/DGX"
    with pytest.raises(TransportError, match="PCIe"):
        macs.inventory(device)
