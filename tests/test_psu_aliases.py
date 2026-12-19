import copy

import pytest

from nodetools_runtime.caps import common, psu
from nodetools_runtime.core.inventory import Host
from nodetools_runtime.core.model import Device
from nodetools_runtime.oem.vendors.smc.nvl.gb300.powershelf import LiteOnPowerShelf

BASE = "/redfish/v1/Chassis/"


class Redfish:
    def __init__(self, data):
        self.data = data
        self.requests = []

    def get(self, path):
        self.requests.append(path)
        return copy.deepcopy(self.data.get(path))


def shelf():
    data = {BASE.rstrip("/"): {"Members": [
        {"@odata.id": BASE + "PowerShelf_0"},
        {"@odata.id": BASE + "powershelf"},
    ]}}
    for view in ("PowerShelf_0", "powershelf"):
        collection = BASE + view + "/PowerSubsystem/PowerSupplies"
        data[collection + "?$expand=."] = {
            "Members": [{"@odata.id": collection + "/" + str(i)} for i in range(6)]
        }
        for i in range(6):
            data[collection + "/" + str(i)] = {
                "@odata.id": collection + "/" + str(i),
                "Id": str(i), "Name": "Power Supply " + str(i),
                "SerialNumber": "SERIAL-" + str(i),
                "Manufacturer": "LITE-ON", "Model": "SP-2552-6RB",
                "FirmwareVersion": "1", "Status": {"Health": "OK"},
            }
    data[BASE + "PowerShelf_0/Power"] = {"PowerSupplies": []}
    data[BASE + "powershelf/Power"] = {"PowerSupplies": [{
        "@odata.id": BASE + "powershelf/Power/Oem/LiteOn/PowerUnits/" + str(i),
        "MemberId": "powerdevice" + str(i), "Name": "Power Supply",
        "SerialNumber": "SERIAL-" + str(i), "Manufacturer": "LITE-ON",
        "PowerInputWatts": 900 + i, "Status": {"Health": "OK"},
    } for i in range(6)]}
    rf = Redfish(data)
    d = Device(Host("shelf-01", "192.0.2.51", {}, ["powershelf"]),
               redfish_factory=lambda _: rf)
    return d, rf


def test_generic_aliases_return_six_complete_supplies():
    device, rf = shelf()
    rows = psu.collect(device)
    assert len(rows) == 6
    assert {r["id"] for r in rows} == {str(i) for i in range(6)}
    assert {r["input_watts"] for r in rows} == set(range(900, 906))
    assert all(r["model"] == "SP-2552-6RB" for r in rows)
    assert all(r["value"] != "NA" for r in rows)
    assert all("/powershelf/" in r["source"] for r in rows)
    assert not any("/" + bad + "/" in p for p in rf.requests
                   for bad in ("DGX", "1", "PDB_0", "Chassis_0", "System.Embedded.1"))


def test_liteon_reads_only_canonical_view_and_merges_legacy_power():
    device, rf = shelf()
    device.odm = LiteOnPowerShelf()
    from types import SimpleNamespace
    device.options = SimpleNamespace(details=True)
    rows = psu.collect(device)
    assert len(rows) == 6
    assert all(r["input_watts"] is not None for r in rows)
    assert len(rf.requests) == 8
    assert all(p.startswith(BASE + "powershelf/") for p in rf.requests)


def test_liteon_respects_explicit_chassis():
    device, rf = shelf()
    device.odm = LiteOnPowerShelf()
    device.vars["chassis_id"] = "PowerShelf_0"
    rows = psu.collect(device)
    assert len(rows) == 6
    assert all(p.startswith(BASE + "PowerShelf_0/") for p in rf.requests)


def test_liteon_falls_back_when_canonical_view_is_absent():
    device, rf = shelf()
    device.odm = LiteOnPowerShelf()
    rf.data[BASE + "PowerShelf_0/Power"] = copy.deepcopy(rf.data[BASE + "powershelf/Power"])
    for path in list(rf.data):
        if path.startswith(BASE + "powershelf/"):
            del rf.data[path]
    rf.data[BASE.rstrip("/")]["Members"] = [{"@odata.id": BASE + "PowerShelf_0"}]
    rows = psu.collect(device)
    assert len(rows) == 6
    assert BASE.rstrip("/") in rf.requests
    assert {r["input_watts"] for r in rows} == set(range(900, 906))
    assert not any("/DGX/" in p for p in rf.requests)


def test_alias_wattage_changes_do_not_create_duplicate_slots():
    device, rf = shelf()
    rf.data[BASE + "PowerShelf_0/Power"] = copy.deepcopy(rf.data[BASE + "powershelf/Power"])
    for item in rf.data[BASE + "PowerShelf_0/Power"]["PowerSupplies"]:
        item["PowerInputWatts"] += 20
        item["@odata.id"] = item["@odata.id"].replace("/powershelf/", "/PowerShelf_0/")
    rows = psu.collect(device)
    assert len(rows) == 6
    assert {r["input_watts"] for r in rows} == set(range(900, 906))


@pytest.mark.parametrize("serial", [None, "unknown", "0", "not available", "distinct"])
def test_distinct_chassis_psus_with_same_slot_and_watts_are_preserved(serial):
    device, rf = shelf()
    rf.data = {BASE.rstrip("/"): {"Members": [
        {"@odata.id": BASE + "a"}, {"@odata.id": BASE + "b"},
    ]}}
    for view in ("a", "b"):
        collection = BASE + view + "/PowerSubsystem/PowerSupplies"
        rf.data[collection + "?$expand=."] = {"Members": [{
            "@odata.id": collection + "/0", "Id": "0", "Name": "PSU 0",
            "SerialNumber": view if serial == "distinct" else serial,
            "Manufacturer": "maker", "PowerInputWatts": 100,
        }]}
    rows = psu.collect(device)
    assert len(rows) == 2
    assert len({r["source"] for r in rows}) == 2


@pytest.mark.parametrize("source", ["live", "probe", "profile"])
def test_discovered_chassis_are_authoritative(source):
    device, rf = shelf()
    expected = ["PowerShelf_0", "powershelf"]
    if source == "probe":
        device.probe = {"chassis": ["powershelf"]}
        expected = ["powershelf"]
    elif source == "profile":
        device.profile = {"chassis": ["powershelf"]}
        expected = ["powershelf"]
    assert common.chassis_list(device, ("DGX", "1", "Chassis_0")) == expected
    assert common.chassis_list(device, ("PDB_0",)) == expected


def test_chassis_defaults_remain_available_when_discovery_fails():
    device, rf = shelf()
    rf.data = {}
    assert common.chassis_list(device, ("1", "DGX", "1")) == ["1", "DGX"]


def test_liteon_bulk_normal_read_is_one_get_with_stable_slot_ids():
    device, rf = shelf()
    device.odm = LiteOnPowerShelf()
    rows = psu.collect(device)
    assert [r["id"] for r in rows] == [str(i) for i in range(6)]
    assert all(r["input_watts"] is not None for r in rows)
    assert rf.requests == ["/redfish/v1/Chassis/powershelf/Power"]

@pytest.mark.parametrize("serial", [None, "unknown", "0"])
def test_absent_psu_views_merge_by_unique_physical_bay_without_serial(serial):
    device, rf = shelf()
    collection = BASE + "1/PowerSubsystem/PowerSupplies"
    rf.data = {
        collection + "?$expand=.": {"Members": [
            {"@odata.id": collection + "/" + str(i), "Id": str(i),
             "Name": "Power Supply Bay " + str(i), "SerialNumber": serial,
             "Status": {"State": "Absent"}} for i in range(1, 7)]},
        BASE + "1/Power": {"PowerSupplies": [
            {"MemberId": str(i-1), "Name": "Power Supply Bay " + str(i),
             "SerialNumber": serial, "Status": {"State": "Absent"}} for i in range(1, 7)]},
    }
    rows = psu._from_power_supplies(device, ("1", "both"))
    assert len(rows) == 6
    assert [r["id"] for r in rows] == [str(i) for i in range(1, 7)]
    assert all(r["health"] == "Absent" and r["value"] == "NA" for r in rows)


@pytest.mark.parametrize("variant", ["different-serials", "ambiguous-name"])
def test_same_bay_name_does_not_merge_conflicting_or_ambiguous_supplies(variant):
    device, rf = shelf()
    collection = BASE + "1/PowerSubsystem/PowerSupplies"
    detail = {"@odata.id": collection + "/1", "Id": "1", "Name": "Power Supply Bay 1"}
    old = {"MemberId": "0", "Name": detail["Name"]}
    if variant == "different-serials":
        detail["SerialNumber"], old["SerialNumber"] = "modern-unit", "legacy-unit"
    legacy = [old] if variant == "different-serials" else [old, dict(old, MemberId="2")]
    rf.data = {collection+"?$expand=.": {"Members": [detail]},
               BASE+"1/Power": {"PowerSupplies": legacy}}
    assert len(psu._from_power_supplies(device, ("1", "both"))) == 1 + len(legacy)

@pytest.mark.parametrize("known_side", ["legacy", "modern"])
def test_unique_bay_aliases_merge_when_only_one_view_has_a_serial(known_side):
    device, rf = shelf()
    collection = BASE + "1/PowerSubsystem/PowerSupplies"
    modern = {"@odata.id": collection+"/1", "Id":"1", "Name":"Power Supply Bay 1", "Status":{"State":"Absent"}}
    legacy = {"MemberId":"0", "Name":"Power Supply Bay 1", "Status":{"State":"Absent"}}
    (legacy if known_side=="legacy" else modern)["SerialNumber"]="saved-unit"
    rf.data={collection+"?$expand=.":{"Members":[modern]},BASE+"1/Power":{"PowerSupplies":[legacy]}}
    rows=psu._from_power_supplies(device,("1","both"))
    assert len(rows)==1 and rows[0]["id"]=="1"

def test_real_absent_psu_sample_replays_six_bays_through_cli(monkeypatch,capsys):
    from pathlib import Path
    from nodetools_runtime import cli
    from nodetools_runtime.core import runtime
    def no_network(*a,**k):raise AssertionError("offline regression opened a live transport")
    monkeypatch.setattr(runtime,"Redfish",no_network)
    monkeypatch.setattr(runtime,"Ipmi",no_network)
    path=Path(__file__).parent/"fixtures/smc_absent_psu_aliases.json"
    assert cli.main(["redfish","replay",str(path),"nodepsu","--expect-rows","6",
        "--expect-path","/redfish/v1/Chassis/1/PowerSubsystem/PowerSupplies?$expand=.",
        "--expect-path","/redfish/v1/Chassis/1/Power"])==0
    output=capsys.readouterr()
    assert output.out.count("snapshot:")==6
    assert output.out.count("Absent")==6
