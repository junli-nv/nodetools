"""Default CLI preserves each OEM's legacy fields, records and device order."""
from copy import deepcopy
from unittest.mock import Mock
import pytest
from nodetools_runtime import cli, oem, subjects
from nodetools_runtime.core import model, runtime
from nodetools_runtime.core.inventory import Host

class RF:
    def __init__(self,data):self.data=data;self.requests=[]
    def get(self,path):
        self.requests.append(path)
        return deepcopy(self.data.get(path))
    def set_deadline(self,*args):pass
    def close(self):pass

def device(vendor,rf,**variables):
    d=model.Device(Host("offline","192.0.2.1",
        dict(oem=vendor,platform="hgx",gpu="b300",**variables),["compute"]))
    d.redfish=rf;d.ipmi=Mock();d.odm=oem.for_device(d)
    return d

def collection(data,base,rows):
    data[base]={"Members":[{"@odata.id":base+"/"+str(i)} for i in range(len(rows))],
                "Members@odata.count":len(rows)}
    for i,row in enumerate(rows):data[base+"/"+str(i)]=row

CASES=[("ami","1","1"),("byd","Self","Self"),("compal","Self","BMC"),
       ("dgx","DGX","BMC"),("gigabyte","1","1"),("netweb","System_0","BMC_0"),
       ("smc","1","1")]

def fixture(vendor,system,manager):
    host="/redfish/v1/Systems/"+system+"/EthernetInterfaces"
    bmc="/redfish/v1/Managers/"+manager+"/EthernetInterfaces"
    rows=[
      dict(Id="9",Name="AOC LAN 9",Description="adapter model",MACAddress="AA:BB:CC:DD:EE:FF",
           LinkStatus="Down",SpeedMbps=0,UefiDevicePath="PciRoot9"),
      dict(Id="2",Name="AOC LAN 2",Description=None,MACAddress="02:00:00:00:00:02",
           LinkStatus=None,SpeedMbps=None),
      dict(Id="ToManager",Name="Host Ethernet Interface",Description="Host Network Interface",
           MACAddress="00:00:00:00:00:00",LinkStatus="LinkUp",SpeedMbps=100)]
    manager_rows=[dict(Id="ToHost",Name="Manager Ethernet Interface",Description="Management Network Interface",
                      MACAddress="02:00:00:00:00:BB",PermanentMACAddress="02:00:00:00:00:AA",
                      LinkStatus="LinkDown",SpeedMbps=0)]
    data={};collection(data,host,rows);collection(data,bmc,manager_rows)
    if vendor=="smc":
        expected=[
          "offline: 9,AOC LAN 9,adapter model,AA:BB:CC:DD:EE:FF,Down,0",
          "offline: 2,AOC LAN 2,null,02:00:00:00:00:02,null,null",
          "offline: ToManager,Host Ethernet Interface,Host Network Interface,00:00:00:00:00:00,LinkUp,100",
          "offline: ToHost,Manager Ethernet Interface,Management Network Interface,02:00:00:00:00:BB,LinkDown,0"]
    else:
        address="02:00:00:00:00:AA" if vendor=="dgx" else "02:00:00:00:00:BB"
        expected=["offline: 9\tAA:BB:CC:DD:EE:FF\tPciRoot9",
                  "offline: 2\t02:00:00:00:00:02\tnull",
                  "offline: ToManager\t00:00:00:00:00:00\tnull",
                  "offline: ToHost\t"+address]
    return data,expected

@pytest.mark.parametrize("vendor,system,manager",CASES)
@pytest.mark.parametrize("explicit",[False,True])
def test_complete_legacy_fields_and_device_order(vendor,system,manager,explicit):
    if explicit:system,manager="SelectedSystem","SelectedManager"
    data,expected=fixture(vendor,system,manager);rf=RF(data)
    d=device(vendor,rf,**(dict(system_id=system,manager_id=manager) if explicit else {}))
    assert subjects.macs(d,None,None)==expected
    assert not d.ipmi.mock_calls

@pytest.mark.parametrize("vendor,system,manager",CASES)
def test_complete_default_through_cli(tmp_path,monkeypatch,capsys,vendor,system,manager):
    data,expected=fixture(vendor,system,manager);rf=RF(data)
    path=tmp_path/"inventory.ini"
    path.write_text("[all:vars]\noem="+vendor+"\nplatform=hgx\ngpu=b300\n"+
       "bmc_username=fixture\nbmc_password=fixture\nipmi_bmc_username=fixture\nipmi_bmc_password=fixture\n"+
       "[compute]\noffline host=192.0.2.1\n")
    monkeypatch.setattr(runtime,"Redfish",lambda *a,**k:rf)
    monkeypatch.setattr(runtime,"Ipmi",lambda *a,**k:Mock())
    monkeypatch.setattr(runtime.scan,"load",lambda *a:None)
    assert cli.main(["nodemacs","offline","-i",str(path)])==0
    output=capsys.readouterr()
    assert output.out.splitlines()==expected and not output.err

@pytest.mark.parametrize("vendor",["aivres","kaytus"])
def test_aivres_full_port_fields_addresses_and_manager(vendor):
    base="/redfish/v1/Chassis/1/NetworkAdapters";card=base+"/card"
    ports=[card+"/NetworkPorts/"+str(i) for i in range(3)]
    bmc="/redfish/v1/Managers/1/EthernetInterfaces"
    data={base:{"Members":[{"@odata.id":card}]},
          card:{"Oem":{"Public":{"CardModel":"MCX713106AS-VEAT","DeviceLocator":"CPU0_PE1_H_NVLINK",
             "NetworkTechnology":"Ethernet","NetworkPorts":[{"@odata.id":p} for p in ports]}}}}
    for i,path in enumerate(ports):
        data[path]={"Oem":{"Public":{"BDF":"0000/2d/00/00"}},"VendorId":None,
          "AssociatedNetworkAddresses":["00:00:00:00:00:00"] if i<2 else ["AA-BB-CC-DD-EE-FF","02:00:00:00:00:01"],
          "LinkStatus":"Down" if i==0 else None,"CurrentLinkSpeedMbps":0 if i==0 else None}
    collection(data,bmc,[dict(Id="eth0",Name="Manager Ethernet Interface",
       PermanentMACAddress="02:00:00:00:00:AA",MACAddress="02:00:00:00:00:BB",LinkStatus="LinkUp",SpeedMbps=1000)])
    assert subjects.macs(device(vendor,RF(data)),None,None)==[
      "offline: 0000/2d/00/00,null,00:00:00:00:00:00,Down,0,MCX713106AS-VEAT,CPU0_PE1_H_NVLINK,Ethernet",
      "offline: 0000/2d/00/00,null,00:00:00:00:00:00,null,null,MCX713106AS-VEAT,CPU0_PE1_H_NVLINK,Ethernet",
      "offline: 0000/2d/00/00,null,AA:BB:CC:DD:EE:FF,null,null,MCX713106AS-VEAT,CPU0_PE1_H_NVLINK,Ethernet",
      "offline: 0000/2d/00/00,null,02:00:00:00:00:01,null,null,MCX713106AS-VEAT,CPU0_PE1_H_NVLINK,Ethernet",
      "offline: eth0,Manager Ethernet Interface,02:00:00:00:00:AA,LinkUp,1000"]

def test_manager_pages_keep_all_records():
    base="/redfish/v1/Managers/1/EthernetInterfaces"
    data={base:{"Members":[{"@odata.id":base+"/9"}],"Members@odata.count":2,
          "Members@odata.nextLink":base+"?$skip=1"},
          base+"/9":{"Id":"9","MACAddress":None},
          base+"?$skip=1":{"Members":[{"@odata.id":base+"/2"}],"Members@odata.count":2},
          base+"/2":{"Id":"2","MACAddress":"00:00:00:00:00:00"}}
    d=device("smc",RF(data))
    assert d.odm.bmc_macs(d)==[
      "offline: 9,null,null,null,null,null","offline: 2,null,null,00:00:00:00:00:00,null,null"]

def test_dell_keeps_link_fields_in_device_order():
    base="/redfish/v1/Systems/System.Embedded.1/EthernetInterfaces"
    data={base+"?$expand=*($levels=1)":{"Members@odata.count":2,"Members":[
       dict(Id="9",MACAddress="00:00:00:00:00:00",UefiDevicePath="PciRoot",LinkStatus="Down",SpeedMbps=0),
       dict(Id="2",MACAddress="02:00:00:00:00:02")]}}
    assert subjects.macs(device("dell",RF(data)),None,None)==[
       "offline: 9,00:00:00:00:00:00,PciRoot,Down,0",
       "offline: 2,02:00:00:00:00:02,null,null,null"]


def test_lenovo_retains_legacy_fields_and_port_order():
    base="/redfish/v1/Chassis/Selected/NetworkAdapters"
    port="/redfish/v1/Chassis/Selected/NetworkPorts/9"
    data={};collection(data,base,[dict(Model="CX7",Name="Slot 9",
          Controllers=[{"Links":{"Ports":[{"@odata.id":port}]}}])])
    data[port]={"@odata.id":port,"Oem":{"Lenovo":{"PermanentAddress":"AA:BB:CC:DD:EE:FF"}},
                "LinkNetworkTechnology":"Ethernet","LinkStatus":"Down","CurrentSpeedGbps":0}
    d=device("lenovo",RF(data),chassis_id="Selected")
    assert subjects.macs(d,None,None)==[
        "offline: CX7,Slot 9,"+port+",AA:BB:CC:DD:EE:FF,Ethernet,Down,0"]

def archive_cases():
    import json
    from pathlib import Path
    return json.loads((Path(__file__).parent/"fixtures/nodemacs_archive_output.json").read_text())["cases"]

@pytest.mark.parametrize("case",archive_cases(),ids=lambda c:c["archive"].split("/")[-1])
def test_complete_archive_output_through_actual_runner_cli(case,capsys):
    import json
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    records=json.loads((root/"docs/certified-reads.json").read_text())["records"]
    ident=case["identity"]
    record=next(r for r in records if r["capability"]=="macs" and r["model"]==ident["model"]
                and r["bmc_firmware"]==ident["bmc_fw"].split("(")[0])
    argv=["redfish","replay",str(root/case["archive"]),"nodemacs",
          "--expect-rows",str(len(case["lines"]))]
    for path in record["direct_requests"]:argv.extend(["--expect-path",path])
    assert cli.main(argv)==0
    captured=capsys.readouterr()
    assert captured.out.splitlines()==case["lines"]
    assert "not captured" not in captured.err


def test_wistron_current_machine_snapshot_retains_all_boot_records(capsys):
    from pathlib import Path
    import re
    root=Path(__file__).resolve().parents[1]
    archive=next((root/"docs/hardware/wistron/nvl/gb300/compute_tray/redfish-archives").glob("*.redfish.json.gz"))
    path="/redfish/v1/Systems/system/BootOptions?$expand=."
    import gzip, json
    base = "/redfish/v1/Managers/BMC_0/EthernetInterfaces"
    assert cli.main(["redfish","replay",str(archive),"nodemacs",
                     "--expect-rows","10","--expect-path",path,
                     "--expect-path",base+"?$expand=."]) == 0
    rows = capsys.readouterr().out.splitlines()
    assert len(rows) == 10
    assert sum(bool(re.search(r"^snapshot:OS Boot\w+ (?:[0-9a-f]{2}:){5}[0-9a-f]{2} ",row,re.I)) for row in rows)==6
    assert rows[6]=="snapshot:OS Boot000C NA UEFI: PXE IPv4 Intel(R) Ethernet Server Adapter I210-T1"
    with gzip.open(archive) as stream:
        data = json.load(stream)["resources"]
    for index, name in enumerate(("eth0", "eth1", "hostusb0"), 7):
        item = data[base+"/"+name]["body"]
        assert rows[index] == (f"snapshot:BMC {name} {item['MACAddress']} "
                               f"link={item['LinkStatus']} speed_mbps={item['SpeedMbps']}")
    sample = json.loads(next(archive.parent.rglob("gb300-bianca-pdb.json")).read_text())["samples"][0]
    proof = sample["mac_field_coverage"]["host_evidence"]
    assert proof["boot"] == "Boot000C" and proof["permanent"].replace(":", "") in proof["uefi"]
    assert all(proof["permanent"] not in row for row in rows)


def test_wistron_structured_uefi_path_preserves_mac_name_and_path():
    from nodetools_runtime.oem.vendors.wistron.nvl.gb300.compute_tray import WistronGb300
    base="/redfish/v1/Systems/Selected/BootOptions"
    path="PciRoot(0x5)/MAC(02ABCDEF1234,0x1)/IPv4(0.0.0.0)"
    rf=RF({base+"?$expand=.":{"Members":[{"@odata.id":base+"/Boot000C",
        "Id":"Boot000C","DisplayName":"UEFI: PXE IPv4 Intel I210","UefiDevicePath":path}],
        "Members@odata.count":1}})
    d=device("smc",rf,system_id="Selected")
    d.odm=WistronGb300()
    manager="/redfish/v1/Managers/BMC_0/EthernetInterfaces?$expand=."
    rf.data[manager]={"Members":[],"Members@odata.count":0}
    assert subjects.macs(d,None,None)==[
        "offline:OS Boot000C 02:AB:CD:EF:12:34 UEFI: PXE IPv4 Intel I210 uefi="+path]
    assert rf.requests==[base+"?$expand=.",manager]


def test_aivres_retains_port_without_address_and_function_mac_fallback():
    base="/redfish/v1/Chassis/1/NetworkAdapters";card=base+"/card"
    port=card+"/NetworkPorts/1";functions=card+"/NetworkDeviceFunctions"
    data={base:{"Members":[{"@odata.id":card}]},
          card:{"Oem":{"Public":{"CardModel":"CX8","DeviceLocator":"Slot1",
                 "NetworkPorts":[{"@odata.id":port}]}}},
          port:{"Oem":{"Public":{"BDF":"0000/19/00/00"}},"LinkStatus":"Down","CurrentLinkSpeedMbps":0},
          functions:{"Members":[{"@odata.id":functions+"/1"}]},
          functions+"/1":{"Id":"function1","Ethernet":{"PermanentMACAddress":"","MACAddress":"02:00:00:00:00:09"}},
          "/redfish/v1/Managers/1/EthernetInterfaces":{"Members":[]}}
    d=device("aivres",RF(data))
    assert subjects.macs(d,None,None)==[
        "offline: 0000/19/00/00,null,null,Down,0,CX8,Slot1,null",
        "offline: function1,null,02:00:00:00:00:09,null,null,CX8,Slot1,null"]


def test_dell_csv_quotes_uefi_commas():
    import csv
    base="/redfish/v1/Systems/System.Embedded.1/EthernetInterfaces"
    path="PciRoot(0x13)/Pci(0x2,0x0)/MAC(020000000001,0x1)"
    data={base+"?$expand=*($levels=1)":{"Members@odata.count":1,"Members":[
        dict(Id="NIC.Slot.1-1-1",MACAddress="02:00:00:00:00:01",
             UefiDevicePath=path,LinkStatus="Down",SpeedMbps=0)]}}
    row=subjects.macs(device("dell",RF(data)),None,None)[0].split(": ",1)[1]
    assert list(csv.reader([row]))==[["NIC.Slot.1-1-1","02:00:00:00:00:01",path,"Down","0"]]

def smc_gb300_archive():
    from pathlib import Path
    return next((Path(__file__).resolve().parents[1]/"docs/hardware/smc/nvl/gb300/compute_tray/redfish-archives").glob("*.redfish.json.gz"))

def test_smc_gb300_keeps_all_mac_pci_and_boot_fields(capsys):
    import csv
    from nodetools_runtime.audit import redfish_snapshot
    archive=smc_gb300_archive()
    snapshot=redfish_snapshot.load(archive)
    base="/redfish/v1/Systems/System_0/BootOptions?$expand=."
    assert cli.main(["redfish","replay",str(archive),"nodemacs","--expect-rows","11","--expect-path",base,
                     "--expect-path","/redfish/v1/Managers/BMC_0/EthernetInterfaces?$expand=."])==0
    output=capsys.readouterr()
    rows=[next(csv.reader([line.split(": ",1)[1]])) for line in output.out.splitlines()]
    options=[row for row in snapshot["resources"][base]["body"]["Members"] if "MAC(" in row.get("UefiDevicePath","")]
    manager = "/redfish/v1/Managers/BMC_0/EthernetInterfaces/"
    members = [snapshot["resources"][manager + name]["body"]
               for name in ("eth0", "eth1", "hmcusb0", "hostusb0")]
    assert members[1]["LinkStatus"] == "LinkDown"
    assert rows[len(options):] == [["BMC", item["Id"], item["MACAddress"]] for item in members]
    rows = rows[:len(options)]
    assert [row[1] for row in rows]==[option["Id"] for option in options]
    assert [row[3] for row in rows]==["S0/B3/D0/F0","S2/B3/D0/F0","S5/B9/D0/F0",
                                    "S16/B3/D0/F0","S18/B3/D0/F0","S22/B1/D0/F0","S22/B1/D0/F1"]
    for row,option in zip(rows,options):
        assert len(row)==6 and row[0]=="OS"
        assert row[4:]==[option["DisplayName"],option["UefiDevicePath"]]
        assert row[2].replace(":","").lower() in row[5].lower()
    assert "not captured" not in output.err

def test_smc_gb300_bootorder_retains_descriptions_and_pci(capsys):
    import csv
    from nodetools_runtime.audit import redfish_snapshot
    archive=smc_gb300_archive();snapshot=redfish_snapshot.load(archive)
    assert cli.main(["redfish","replay",str(archive),"nodebootorder"])==0
    output=capsys.readouterr()
    rows=[next(csv.reader([line.split(": ",1)[1]])) for line in output.out.splitlines()]
    order=snapshot["resources"]["/redfish/v1/Systems/System_0"]["body"]["Boot"]["BootOrder"]
    assert [row[0] for row in rows]==order
    assert all(len(row)==3 and row[1]!="null" and row[2]!="null" for row in rows)
    assert rows[0][0]=="Boot0007" and "PciRoot(0x16)" in rows[0][2]


def test_wistron_bmc_members_preserve_order_and_unavailable_addresses():
    from nodetools_runtime.oem.vendors.wistron.nvl.gb300.compute_tray import WistronGb300
    base = "/redfish/v1/Managers/Selected/EthernetInterfaces"
    more = base + "?page=2"
    rf = RF({
        base: {"Members": [{"@odata.id": base + "/z"}], "Members@odata.count": 2,
               "Members@odata.nextLink": more},
        base + "/z": {"Id": "z", "MACAddress": "00:00:00:00:00:00",
                      "LinkStatus": "LinkDown", "SpeedMbps": 0},
        more: {"Members": [{"@odata.id": base + "/a", "Id": "a", "MACAddress": None,
                            "PermanentMACAddress": "02:00:00:00:00:02"}]},
    })
    d = device("smc", rf, manager_id="Selected")
    assert list(WistronGb300().bmc_macs(d)) == [
        "offline:BMC z 00:00:00:00:00:00 link=LinkDown speed_mbps=0",
        "offline:BMC a NA permanent=02:00:00:00:00:02",
    ]
    assert rf.requests == [base + "?$expand=.", base, base + "/z", more]


def test_smc_gb300_cx8_sample_identity():
    import json
    import re
    from nodetools_runtime.audit import redfish_snapshot

    archive = smc_gb300_archive()
    manifest = archive.parent / "manifests/compute/gb-nvl.json"
    sample = json.loads(manifest.read_text())["samples"][0]
    rows = sample["mac_scope_acceptance"]["cx8_verified"]
    rf = redfish_snapshot.Replay(redfish_snapshot.load(archive))
    opts = rf.get("/redfish/v1/Systems/System_0/BootOptions?$expand=.")["Members"]
    assert len(rows) == 4
    for key in ("bdf", "boot", "vpd_v3", "irot", "firmware", "adapter"):
        assert len({row[key] for row in rows}) == 4
    for row in rows:
        chip = rf.get(row["irot"])
        assert chip["UUID"].replace("-", "") == row["vpd_v3"]
        assert row["irot"].endswith("/IRoT_" + row["firmware"].split("/")[-1])
        assert rf.get(row["firmware"])["RelatedItem"] == [{"@odata.id": row["adapter"]}]
        board = chip["Links"]["ContainedBy"]["@odata.id"]
        assert row["adapter"].startswith(board + "/NetworkAdapters/")
        assert rf.get(row["adapter"] + "/Ports")["Members@odata.count"] == 1
        option, = [t for t in opts if t["Id"] == row["boot"]]
        seg, bus, dev, fn = (int(x, 16) for x in re.split("[:.]", row["bdf"]))
        assert option["DisplayName"].startswith(f"(S{seg}/B{bus}/D{dev}/F{fn})")
        mac = re.search(r"MAC\(([0-9a-fA-F]{12})", option["UefiDevicePath"])[1]
        assert int(mac, 16) - int(row["vpd_v3"][-12:], 16) == row["mac_delta"]


def test_compute_archive_mac_coverage(capsys):
    """Every compute archive needs a field-level replay or a documented limited scope."""
    import csv
    from pathlib import Path
    from nodetools_runtime.audit import redfish_snapshot
    root = Path(__file__).resolve().parents[1]
    limited = {
        "supermicro-hgx-b200-sys-822gs-nbrt-bmc-01.07.07.00-20261205-absent-fans.redfish.json.gz",
        "individual-temp.redfish.json.gz", "ssd-absent.redfish.json.gz",
    }
    covered = {root / case["archive"] for case in archive_cases()}
    for vendor in ("smc", "wistron"):
        path = root / "docs/hardware" / vendor / "nvl/gb300/compute_tray/redfish-archives"
        archive, = path.glob("*.redfish.json.gz")
        covered.add(archive)  # dedicated full BootOptions and Manager tests above
    for archive in sorted((root / "docs/hardware").rglob("*.redfish.json.gz")):
        data = redfish_snapshot.load(str(archive))
        if data["device"].get("role") != "compute" or archive in covered:
            continue
        resources = data["resources"]
        if data.get("capture", {}).get("capabilities") == ["vm"]:
            assert archive.parent.name == "vm-evidence"
            vm = "/redfish/v1/Managers/1/VirtualMedia"
            assert set(resources) == {vm, *(vm + "/VirtualMedia" + str(i) for i in (1, 2, 3))}
            assert not any("/EthernetInterfaces" in uri for uri in resources)
            continue
        if archive.name in limited:
            assert not any("/EthernetInterfaces/" in uri or "/BootOptions?" in uri for uri in resources)
            continue
        assert cli.main(["redfish", "replay", str(archive), "nodemacs"]) == 0, archive
        lines = capsys.readouterr().out.splitlines()
        actual = list(csv.reader(line.split(": ", 1)[1] for line in lines))
        expected = []
        if archive.name.startswith("xe9780-"):
            fields = ("Id", "MACAddress", "UefiDevicePath", "LinkStatus", "SpeedMbps")
            body, = [v["body"] for k, v in resources.items()
                     if "/Systems/" in k and "/EthernetInterfaces?$expand=" in k]
            for row in body["Members"]:
                expected.append(["null" if row.get(k) is None else str(row[k]) for k in fields])
        elif archive.name.startswith("nvidia-hgx-b300-dgx-b300-"):
            for base, fields, count in (
                ("Systems/DGX", ("Id", "MACAddress", "UefiDevicePath"), 6),
                ("Managers/BMC", ("Id", "PermanentMACAddress"), 2),
            ):
                path = "/redfish/v1/" + base + "/EthernetInterfaces?$expand=."
                interfaces = resources[path]["body"]["Members"]
                assert len(interfaces) == count
                for interface in interfaces:
                    line = "\t".join("null" if interface.get(k) is None else str(interface[k])
                                     for k in fields)
                    prefix = lines[len(expected)].split(": ", 1)[1]
                    assert prefix.startswith(line + "	")
                    expected.append(next(csv.reader([line])))
            from test_dgx_b300_ports import check_ports
            check_ports([line.split(": ", 1)[1] for line in lines], resources)
            assert len(expected) == 8
            continue
        elif archive.name.startswith("supermicro-hgx-b200-"):
            fields = ("Id", "Name", "Description", "MACAddress", "LinkStatus", "SpeedMbps")
            host = "/redfish/v1/Systems/1/EthernetInterfaces"
            manager = "/redfish/v1/Managers/1/EthernetInterfaces"
            adapters = resources["/redfish/v1/Chassis/1/NetworkAdapters?$expand=."]["body"]["Members"]
            layout = [(i, str(i + 1), "1", "-") for i in range(8)]
            layout += [(8, "9", "1", "46:00.0"), (8, "9", "2", "46:00.1"),
                       (9, "0", "1", "a2:00.0"), (9, "0", "2", "a2:00.1")]
            host_refs = resources[host + "?$expand=."]["body"]["Members"]
            manager_refs = resources[manager]["body"]["Members"]
            for i, ref in enumerate(host_refs + manager_refs):
                row = resources[ref["@odata.id"]]["body"]
                cells = ["null" if row.get(k) is None else str(row[k]) for k in fields]
                if i < 12:
                    adapter, slot, port, pci = layout[i]
                    cells += ["model=" + adapters[adapter]["Model"], "slot=" + slot,
                              "port=" + port, "pci=" + pci, "source=host"]
                else:
                    scope = "bmc" if i == 13 else "virtual"
                    cells += ["model=-", "slot=-", "port=-", "pci=-", "source=" + scope]
                expected.append(cells)
        elif archive.name.startswith("hpe-generic-"):
            base = "/redfish/v1/Systems/1/"
            physical = "dl325" in archive.name
            path = base + ("BaseNetworkAdapters" if physical else "EthernetInterfaces")
            for ref in resources[path]["body"]["Members"]:
                item = resources[ref["@odata.id"]]["body"]
                if physical:
                    for port in item["PhysicalPorts"]:
                        name = port.get("Name") or str(len(expected))
                        expected.append([item["Id"] + "/" + name, port["MacAddress"]])
                else:
                    expected.append([item["Id"], item.get("PermanentMACAddress") or item["MACAddress"]])
        else:
            pytest.fail(f"Add OEM field and order checks for {archive}")
        assert expected and actual == expected, archive
