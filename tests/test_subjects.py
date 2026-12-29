from inventory_fixtures import DEFAULTS
import pytest

from nodetools_runtime.core import model
from nodetools_runtime import oem
from nodetools_runtime.core.inventory import Host
from nodetools_runtime.subjects import (
    bios,
    boot,
    bootorder,
    eventlog,
    inventory,
    macs,
    netboot,
    power,
    vm,
)


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda *_: None)


class FakeRedfish:
    def __init__(self, data=None, post=None, patch=None):
        self.data = data or {}
        self.posts = {}
        self.post_results = post or {}
        self.patches = {}
        self.patch_results = patch or {}

    def get(self, path, timeout=None):
        return self.data.get(path)

    def post(self, path, body, timeout=None):
        self.posts[path] = body
        return self.post_results.get(path, (200, {}))

    def patch(self, path, body, timeout=None, etag_source=None):
        self.patches[path] = body
        return self.patch_results.get(path, (200, {}))

    def set_deadline(self, value):
        pass

    def close(self):
        pass


class FakeIpmi:
    def __init__(self, power_out="Chassis Power is on", sel=""):
        self.power_out = power_out
        self._sel = sel
        self.calls = []

    def power(self, action):
        self.calls.append(("power", action))
        return self.power_out

    def run(self, *command):
        self.calls.append(("run",) + command)
        return self._sel

    def raw(self, *payload):
        self.calls.append(("raw",) + payload)
        return ""


def _device(role="compute", redfish=None, ipmi=None, odm=None):
    host = Host("cp-01", "10.0.0.1", {}, [role])
    device = model.Device(
        host,
        redfish_factory=lambda h: redfish or FakeRedfish(),
        ipmi_factory=lambda h: ipmi or FakeIpmi(),
    )
    device.odm = odm if odm is not None else oem.get(None)
    return device


# -- power -----------------------------------------------------------------
def test_power_compute_defaults_to_ipmi():
    device = _device(ipmi=FakeIpmi("Chassis Power is on"))
    assert power.collect(device, None, None) == ["cp-01: On"]
    assert device.ipmi.calls == [("power", "status")]


def test_power_compute_normalizes_off_and_redfish_transition():
    from nodetools_runtime.oem.vendors.lenovo.hgx import Lenovo

    ipmi = FakeIpmi("Chassis Power is off")
    assert power.collect(_device(ipmi=ipmi), "status", None) == ["cp-01: Off"]
    rf = FakeRedfish({"/redfish/v1/Systems/1": {"PowerState": "PoweringOn"}})
    assert power.collect(_device(redfish=rf, odm=Lenovo()), "status", None) == [
        "cp-01: PoweringOn"
    ]


def test_power_compute_ipmi_failure_is_reported():
    class Boom(FakeIpmi):
        def power(self, action):
            raise RuntimeError("no route")

    from nodetools_runtime.errors import TransportError
    with pytest.raises(TransportError, match="IPMI power status failed"):
        power.collect(_device(ipmi=Boom()), "status", None)


def test_power_nvsw_status_is_quoted():
    data = {"/redfish/v1/Systems/System_0": {"PowerState": "On"}}
    device = _device("nvswitch", odm=oem.get("gb200"), redfish=FakeRedfish(data))
    assert power.collect(device, "status", None) == ['cp-01: "On"']


def test_power_nvsw_cycle_posts_reset():
    rf = FakeRedfish(post={"/redfish/v1/Systems/System_0/Actions/ComputerSystem.Reset": (200, {})})
    device = _device("nvswitch", odm=oem.get("gb200"), redfish=rf)
    lines = power.collect(device, "cycle", None)
    assert lines == ["cp-01: {}"]
    assert rf.posts["/redfish/v1/Systems/System_0/Actions/ComputerSystem.Reset"] == {
        "ResetType": "PowerCycle"
    }


def test_power_lenovo_cycle_reads_state():
    from nodetools_runtime.oem.vendors.lenovo.hgx import Lenovo

    rf = FakeRedfish(
        data={"/redfish/v1/Systems/1": {"PowerState": "Off"}},
        post={"/redfish/v1/Systems/1/Actions/ComputerSystem.Reset": (200, {})},
    )
    device = _device(redfish=rf, odm=Lenovo())
    lines = power.collect(device, "cycle", None)
    assert lines == ["cp-01: Reset action 'On' executed successfully."]
    assert rf.posts["/redfish/v1/Systems/1/Actions/ComputerSystem.Reset"] == {
        "ResetType": "On"
    }


def test_power_smc_status_is_normalized():
    from nodetools_runtime.oem.vendors.smc.hgx.models import Smc

    data = {"/redfish/v1/Systems/1": {"PowerState": "On"}}
    device = _device(redfish=FakeRedfish(data), odm=Smc())
    assert power.collect(device, "status", None) == ["cp-01: On"]


def test_power_nvsw_reseat_defaults_to_status():
    data = {"/redfish/v1/Systems/System_0": {"PowerState": "On"}}
    rf = FakeRedfish(data)
    device = _device("nvswitch", odm=oem.get("gb200"), redfish=rf)
    assert power.collect(device, "reseat", None) == ['cp-01: "On"']
    assert rf.posts == {}


@pytest.mark.parametrize("system_id", [None, "Self"])
def test_power_nvsw_compal_uses_independent_read_only_discovery(system_id):
    from nodetools_runtime.errors import CapUnsupported
    from nodetools_runtime.oem.redfish import RedfishDiscovery

    path = "/redfish/v1/Systems/Self"
    rf = FakeRedfish({
        "/redfish/v1/Systems": {"Members": [{"@odata.id": path}]},
        path: {
            "PowerState": "On",
            "Actions": {"#ComputerSystem.Reset": {
                "target": path + "/Actions/ComputerSystem.Reset",
                "ResetType@Redfish.AllowableValues": ["FullPowerCycle"],
            }},
        },
    })
    variables = {"platform": "nvl", "oem": "compal"}
    if system_id:
        variables["system_id"] = system_id
    device = model.Device(Host("fabric-01", variables=variables, groups=["nvswitch"]))
    device.redfish = rf
    device.odm = oem.for_device(device)
    assert isinstance(device.odm, RedfishDiscovery)
    assert power.collect(device, "status", None) == ["fabric-01: On"]
    with pytest.raises(CapUnsupported, match="no verified nvswitch adapter"):
        power.collect(device, "reseat", None)
    assert rf.posts == {}


def test_power_dgx_reseat_uses_aux_power_cycle_force():
    from nodetools_runtime.oem.vendors.nvidia.hgx.dgx import Dgx

    path = "/redfish/v1/Chassis/BMC/Actions/Oem/NvidiaChassis.AuxPowerReset"
    rf = FakeRedfish(post={path: (200, {"ResetType": "AuxPowerCycleForce"})})
    device = _device(redfish=rf, odm=Dgx())
    lines = power.collect(device, "reseat", None)
    assert any("AuxPowerCycleForce" in line for line in lines)
    assert rf.posts[path] == {"ResetType": "AuxPowerCycleForce"}


# -- eventlog --------------------------------------------------------------
def test_eventlog_base_hmc_lines():
    path = "/redfish/v1/Systems/HGX_Baseboard_0/LogServices/EventLog/Entries"
    data = {
        path: {
            "Members": [
                {"Created": "2024-01-02T03:04:05", "Severity": "Warning",
                 "Message": "fan slow"},
                {"Created": "2024-01-01T00:00:00", "Severity": "OK",
                 "Message": "boot"},
            ]
        }
    }
    lines = eventlog.collect(_device(odm=oem.get("gb200"), redfish=FakeRedfish(data)), "status", None)
    assert lines == [
        "cp-01[HMC]: 2024-01-01T00:00:00\tOK\tboot",
        "cp-01[HMC]: 2024-01-02T03:04:05\tWarning\tfan slow",
    ]


def test_eventlog_nvsw_space_separated():
    path = "/redfish/v1/Systems/System_0/LogServices/EventLog/Entries"
    data = {
        path: {
            "Members": [
                {"Created": "2024-01-01T00:00:00", "Severity": "OK", "Message": "up"}
            ]
        }
    }
    device = _device("nvswitch", odm=oem.get("gb200"), redfish=FakeRedfish(data))
    assert eventlog.collect(device, "status", None) == [
        "cp-01: 2024-01-01T00:00:00 OK up"
    ]


def test_eventlog_dell_posts_clear():
    from nodetools_runtime.oem.vendors.dell.hgx import Dell

    path = "/redfish/v1/Managers/iDRAC.Embedded.1/LogServices/Sel/Entries"
    data = {
        path: {
            "Members": [
                {"Created": "2024-01-01T00:00:00", "Severity": "OK", "Message": "ok"}
            ]
        }
    }
    lines = eventlog.collect(
        _device(redfish=FakeRedfish(data), odm=Dell()), "status", None
    )
    assert lines == ["cp-01: 2024-01-01T00:00:00 OK ok"]


# -- inventory -------------------------------------------------------------
def _firmware_members():
    base = "/redfish/v1/UpdateService/FirmwareInventory"
    return {
        base: {
            "Members": [
                {"@odata.id": base + "/BMC"},
                {"@odata.id": base + "/BIOS"},
            ]
        },
        base + "/BMC": {"Id": "BMC", "Version": "1.0"},
        base + "/BIOS": {"Id": "BIOS", "Version": "2.0"},
    }


def test_inventory_compute_has_no_space_after_colon():
    data = _firmware_members()
    lines = inventory.collect(_device(redfish=FakeRedfish(data)), None, None)
    assert lines == ["cp-01:BMC   1.0", "cp-01:BIOS  2.0"]


def test_inventory_nvsw_has_space_after_colon():
    data = _firmware_members()
    device = _device("nvswitch", redfish=FakeRedfish(data))
    lines = inventory.collect(device, None, None)
    assert lines == ["cp-01: BMC   1.0", "cp-01: BIOS  2.0"]


def test_inventory_lenovo_filters_pending():
    from nodetools_runtime.oem.vendors.lenovo.hgx import Lenovo

    data = _firmware_members()
    data["/redfish/v1/UpdateService/FirmwareInventory/BIOS"]["Version"] = "2.0 Pending"
    lines = inventory.collect(
        _device(redfish=FakeRedfish(data), odm=Lenovo()), None, None
    )
    assert lines == ["cp-01: BMC 1.0"]


def test_inventory_ami_name_style():
    from nodetools_runtime.oem.vendors.ami.hgx import Ami

    base = "/redfish/v1/UpdateService/FirmwareInventory"
    data = {
        base: {"Members": [{"@odata.id": base + "/x"}]},
        base + "/x": {"Name": "CPLD", "Version": "3.1"},
    }
    lines = inventory.collect(
        _device(redfish=FakeRedfish(data), odm=Ami()), None, None
    )
    assert lines == ["cp-01: CPLD 3.1"]


# -- boot ------------------------------------------------------------------
def test_boot_compute_runs_chassis_bootdev():
    from nodetools_runtime.oem.base import Oem

    ipmi = FakeIpmi()
    ipmi._sel = "Boot parameter data: 8004000000"
    device = _device(ipmi=ipmi, odm=Oem())
    assert boot.collect(device, "pxe", None) == ["cp-01: One-time pxe verified via IPMI"]
    assert ("run", "chassis", "bootdev", "pxe") in ipmi.calls


def test_boot_compute_missing_action_never_writes():
    from nodetools_runtime.errors import CapUnsupported
    ipmi = FakeIpmi()
    with pytest.raises(CapUnsupported):
        boot.collect(_device(ipmi=ipmi), None, None)
    assert not ipmi.calls


def test_boot_compute_cdrom():
    ipmi = FakeIpmi()
    ipmi._sel = "Boot parameter data: 8014000000"
    boot.collect(_device(ipmi=ipmi), "cdrom", None)
    assert ("run", "chassis", "bootdev", "cdrom") in ipmi.calls


# -- bootorder -------------------------------------------------------------
def test_bootorder_base_quoted_and_expanded():
    base = "/redfish/v1/Systems/system/BootOptions?$expand=."
    data = {
        base: {
            "Members": [
                {"Id": "Boot0001", "DisplayName": "UEFI PXE",
                 "UefiDevicePath": "PciRoot(0x16)/MAC(A088C2123456,0x1)"},
                {"Id": "Boot0002", "DisplayName": "UEFI Shell",
                 "UefiDevicePath": "VenHw(abcd)"},
            ]
        },
        "/redfish/v1/Systems/system?$select=Boot/BootOrder": {
            "Boot": {"BootOrder": ["Boot0002", "Boot0001"]}
        },
    }
    lines = bootorder(_device(redfish=FakeRedfish(data)), None, None)
    assert lines == [
        'cp-01: "Boot0002"\t"UEFI Shell"\t"VenHw(abcd)"',
        'cp-01: "Boot0001"\t"UEFI PXE"\t"PciRoot(0x16)/MAC(A088C2123456,0x1)"',
    ]


def test_bootorder_ami_comma_unquoted():
    from nodetools_runtime.oem.vendors.ami.hgx import Ami

    base = "/redfish/v1/Systems/1/BootOptions"
    data = {
        base: {"Members": [{"@odata.id": base + "/1"}]},
        base + "/1": {"Id": "Boot0001", "DisplayName": "PXE", "UefiDevicePath": "p"},
        "/redfish/v1/Systems/1?$select=Boot/BootOrder": {
            "Boot": {"BootOrder": ["Boot0001"]}
        },
    }
    device = _device(redfish=FakeRedfish(data), odm=Ami())
    assert bootorder(device, None, None) == ["cp-01: Boot0001,PXE,p"]


def test_bootorder_dell_two_fields():
    from nodetools_runtime.oem.vendors.dell.hgx import Dell

    base = "/redfish/v1/Systems/System.Embedded.1/BootOptions"
    data = {
        base: {"Members": [{"@odata.id": base + "/1"}]},
        base + "/1": {"Id": "Boot0001", "DisplayName": "NIC PXE",
                      "UefiDevicePath": "p"},
        "/redfish/v1/Systems/System.Embedded.1?$select=Boot/BootOrder": {
            "Boot": {"BootOrder": ["Boot0001"]}
        },
    }
    device = _device(redfish=FakeRedfish(data), odm=Dell())
    assert bootorder(device, None, None) == ["cp-01: Boot0001,NIC PXE"]


def test_lenovo_nvl_bootorder_resolves_names_and_preserves_unknown_references():
    from nodetools_runtime.oem.vendors.lenovo.nvl.gb300.compute_tray import LenovoNvl

    system = "/redfish/v1/Systems/System_0"
    options = system + "/BootOptions"
    rf = FakeRedfish({
        system: {
            "Boot": {
                "BootOrder": ["Boot0002", "Boot000A", "Boot0001"],
                "BootOptions": {"@odata.id": options},
            },
        },
        options: {"Members": [
            {"@odata.id": options + "/1"},
            {"@odata.id": options + "/7"},
        ]},
        options + "/1": {"Id": "1", "DisplayName": "UEFI Shell"},
        options + "/7": {
            "Id": "7", "BootOptionReference": "Boot0002", "DisplayName": "UEFI PXE IPv4",
            "UefiDevicePath": "PciRoot(0x0)/MAC(A088C2123456,0x1)/IPv4()",
        },
    })
    device = _device(redfish=rf, odm=LenovoNvl())
    assert bootorder(device, None, None) == [
        "cp-01: Boot0002  UEFI PXE IPv4  PciRoot(0x0)/MAC(A088C2123456,0x1)/IPv4()",
        "cp-01: Boot000A",
        "cp-01: Boot0001  UEFI Shell",
    ]


# -- macs ------------------------------------------------------------------
def test_lenovo_nvl_macs_reports_vendor_model_and_link_from_linked_hardware():
    from nodetools_runtime.oem.vendors.lenovo.nvl.gb300.compute_tray import LenovoNvl

    system = "/redfish/v1/Systems/System_0"
    links = system + "/EthernetInterfaces"
    root = "/redfish/v1/Chassis/Chassis_0"
    function = root + "/NetworkAdapters/nic/NetworkDeviceFunctions/0"
    port = root + "/NetworkAdapters/nic/Ports/0"
    card = root + "/PCIeDevices/1"
    pci = card + "/PCIeFunctions/0"
    address = "02:00:00:00:00:0A"
    rf = FakeRedfish({
        system: {"EthernetInterfaces": {"@odata.id": links}},
        links: {"Members": [
            {"Id": "EthernetInterface0", "MACAddress": address,
             "LinkStatus": "LinkUp", "Links": {"NetworkDeviceFunction": {"@odata.id": function}}},
            {"Id": "VirtualEthernetInterface3", "MACAddress": "02:00:00:00:00:03",
             "LinkStatus": "LinkUp", "SpeedMbps": None},
        ]},
        function: {"Ethernet": {"PermanentMACAddress": address.lower()}, "Links": {
            "PhysicalNetworkPortAssignment": {"@odata.id": port},
            "PCIeFunction": {"@odata.id": pci},
        }},
        port: {"PhysicalPortNumber": 0, "LinkStatus": "LinkDown", "CurrentSpeedGbps": 100},
        pci: {"VendorId": "0x15B3", "DeviceId": "0xA2DC", "Links": {"PCIeDevice": {"@odata.id": card}}},
        card: {"PartNumber": "900-9D3B6-00CN-PA0  "},
    })
    device = _device(redfish=rf, odm=LenovoNvl())
    rows = macs(device, None, None)
    assert rows == [
        f"cp-01: EthernetInterface0,{address}  vendor=NVIDIA  model=NVIDIA BlueField-3  "
        "link=LinkDown  speed=100 Gbps  port=0  part=900-9D3B6-00CN-PA0",
        "cp-01: VirtualEthernetInterface3,02:00:00:00:00:03  vendor=N/A  "
        "model=Virtual Ethernet  link=LinkUp  speed=N/A  port=N/A",
    ]

    rf.data[function]["Ethernet"]["PermanentMACAddress"] = "02:00:00:00:00:09"
    assert macs(device, None, None)[0] == (
        f"cp-01: EthernetInterface0,{address}  vendor=N/A  model=N/A  "
        "link=LinkUp  speed=N/A  port=N/A"
    )


def test_macs_base_preserves_boot_and_manager_records():
    expand = "/redfish/v1/Systems/system/BootOptions?$expand=."
    bmc = "/redfish/v1/Managers/BMC_0/EthernetInterfaces"
    data = {
        expand: {
            "Members": [
                {"Id": "Boot0001", "DisplayName": "UEFI PXE IPv4",
                 "UefiDevicePath":
                     "PciRoot(0x16)/Pci(1|0)/MAC(A088C2123456,0x1)"},
            ]
        },
        bmc: {"Members": [{"@odata.id": bmc + "/eth0"}]},
        bmc + "/eth0": {"Id": "eth0", "MACAddress": "AA:BB:CC:DD:EE:FF"},
    }
    lines = macs(_device(odm=oem.get("gb200"), redfish=FakeRedfish(data)), None, None)
    assert lines == [
        "cp-01:OS Boot0001 A0:88:C2:12:34:56 PciRoot(0x16)/Pci(1|0)",
        "cp-01:BMC eth0 AA:BB:CC:DD:EE:FF",
    ]


# -- bios ------------------------------------------------------------------
def test_bios_base_filters_and_formats():
    path = "/redfish/v1/Systems/system/Bios"
    data = {
        path: {
            "Attributes": {
                "BootOrder": "x",
                "SETUP006": "y",
                "MAPIDS": "z",
                "HyperThreading": True,
                "SomeNum": 4.0,
                "Empty": None,
            }
        }
    }
    lines = bios.collect(_device(odm=oem.get("gb200"), redfish=FakeRedfish(data)), "status", None)
    assert lines == [
        "cp-01:BootOrder=x",
        "cp-01:HyperThreading=true",
        "cp-01:SomeNum=4",
        "cp-01:Empty=null",
    ]


def test_bios_lenovo_base_patches_pending():
    from nodetools_runtime.oem.vendors.lenovo.hgx import Lenovo
    from nodetools_runtime.oem.vendors.lenovo.hgx import _BIOS_BASE

    pending = "/redfish/v1/Systems/1/Bios/Pending"
    rf = FakeRedfish({pending: _BIOS_BASE}, patch={pending: (200, {"ok": True})})
    lines = bios.collect(_device(redfish=rf, odm=Lenovo()), "base", None)
    assert lines == ["cp-01: {", 'cp-01:   "ok": true', "cp-01: }"]
    attributes = rf.patches[pending]["Attributes"]
    assert attributes["SystemSettings_WorkloadProfile"] == "HighPerformanceComputing"


# -- netboot ---------------------------------------------------------------
def test_netboot_generic_pxe_is_an_explicit_one_time_ipmi_action():
    ipmi = FakeIpmi()
    ipmi._sel = "Boot parameter data: 8004000000"
    device = _device(ipmi=ipmi)
    assert "One-time" in netboot.collect(device, "pxe", None)[0]
    assert ipmi.calls == [("run", "chassis", "bootdev", "pxe"),
                          ("run", "chassis", "bootparam", "get", "5")]
    assert not device.redfish.patches


def test_gbxx_prefer_uses_pending_order_without_setting_an_override():
    from types import SimpleNamespace

    system = "/redfish/v1/Systems/system"
    pending = system + "/Settings"
    collection = system + "/BootOptions"
    original = ["Boot0003", "Boot0001", "Boot0004", "Boot0002"]
    data = {
        system: {
            "Boot": {"BootOrder": original},
            "@Redfish.Settings": {"SettingsObject": {"@odata.id": pending}},
        },
        pending: {"Boot": {"BootOrder": original}},
        collection + "?$expand=.": {"Members": [
            {"@odata.id": collection + "/2", "Id": "2", "BootOptionReference": "Boot0002",
             "DisplayName": "UEFI PXE IPv4 BlueField-3",
             "UefiDevicePath": "PciRoot(0x16)/Pci(1,0)/MAC(020000000001,1)/IPv4(0.0.0.0)"},
            {"@odata.id": collection + "/4", "Id": "4", "BootOptionReference": "Boot0004",
             "DisplayName": "UEFI PXE IPv6 BlueField-3",
             "UefiDevicePath": "PciRoot(0x16)/Pci(1,0)/MAC(020000000001,1)/IPv6(::)"},
        ]},
    }
    rf = FakeRedfish(data)
    device = _device(redfish=rf, odm=oem.get("gb200"))
    device.vars.update({"platform": "nvl"})
    assert "rank=3" in netboot.collect(device, None, None)[0]
    assert not rf.patches
    options = SimpleNamespace(netboot_filters={"uefi_path": "PciRoot(0x16)/Pci(1,0)"})
    plan = netboot.collect(device, "prefer", options)
    assert plan.target == pending
    assert plan.after["BootOrder"] == ["Boot0002", "Boot0003", "Boot0001", "Boot0004"]
    assert not rf.patches

    def update(path, body, etag_source=None):
        assert path == etag_source == pending
        assert body == {"Boot": plan.after}
        data[path] = body
        return 200, {}

    rf.patch = update
    assert "verified" in netboot.apply(device, plan)[0]



def test_aivres_netboot_stages_network_bbs_and_reads_it_back():
    from types import SimpleNamespace
    from nodetools_runtime.oem.vendors.kaytus.hgx.kr9288_x3 import KaytusKr9288

    sys = "/redfish/v1/Systems/1"
    bios_path = sys + "/Bios"
    settings = bios_path + "/Settings"
    key = "NetworkBbsPriority"
    original = [
        {"BootOptionNumber": 2, "DescriptionName": "UEFI PXE IPv4 02:00:00:00:00:01"},
        {"BootOptionNumber": 6, "DescriptionName": "UEFI PXE IPv4 02:00:00:00:00:02"},
    ]
    data = {sys: {}, bios_path: {"Attributes": {key: original}}, settings: {"Attributes": {}}}
    rf = FakeRedfish(data)
    device = _device(redfish=rf, odm=KaytusKr9288())
    opts = SimpleNamespace(netboot_filters={"mac": "020000000002"})
    plan = netboot.collect(device, "prefer", opts)
    assert plan.after == {key: list(reversed(original))}
    assert "02:00:00:00:00:02" in netboot.describe(device, plan)[2]

    def stage(path, body, etag_source=None):
        assert path == settings and etag_source == bios_path
        assert body == {"Attributes": plan.after}
        data[path] = body
        return 200, {}

    rf.patch = stage
    assert "verified" in netboot.apply(device, plan)[0]
    assert any("Pending PXE order" in line for line in netboot.collect(device, "status", None))
    assert data[bios_path]["Attributes"][key] == original
    assert not rf.posts


# -- aivres ----------------------------------------------------------------
def test_aivres_power_status_is_normalized():
    from nodetools_runtime.oem.vendors.aivres.hgx.models import Aivres

    data = {"/redfish/v1/Systems/1": {"PowerState": "On"}}
    device = _device(redfish=FakeRedfish(data), odm=Aivres())
    assert power.collect(device, "status", None) == ["cp-01: On"]


def test_aivres_power_reset_posts_system_1():
    from nodetools_runtime.oem.vendors.aivres.hgx.models import Aivres

    rf = FakeRedfish()
    lines = power.collect(_device(redfish=rf, odm=Aivres()), "reset", None)
    assert lines == ["cp-01: {}"]
    assert rf.posts["/redfish/v1/Systems/1/Actions/ComputerSystem.Reset"] == {
        "ResetType": "ForceRestart"
    }


def test_aivres_bootorder_sorts_by_number():
    from nodetools_runtime.oem.vendors.aivres.hgx.models import Aivres

    path = "/redfish/v1/Systems/1/Bios"
    data = {
        path: {
            "Attributes": {
                "NetworkBbsPriority": [
                    {"BootOptionNumber": 2, "DescriptionName": "B",
                     "DevicePath": "p2"},
                    {"BootOptionNumber": 1, "DescriptionName": "A",
                     "DevicePath": "p1"},
                ]
            }
        }
    }
    device = _device(redfish=FakeRedfish(data), odm=Aivres())
    assert bootorder(device, None, None) == [
        "cp-01: 1,A,p1",
        "cp-01: 2,B,p2",
    ]


def test_aivres_eventlog_hmc_quoted_suggestion():
    from nodetools_runtime.oem.vendors.aivres.hgx.models import Aivres

    path = "/redfish/v1/Managers/1/LogServices/IDL/Entries"
    data = {
        path: {
            "Members": [
                {"Created": "2024-01-01T00:00:00", "Severity": "Warning",
                 "Message": "fan", "Oem": {"Public": {"HandlingSuggestion": "fix"}}}
            ]
        }
    }
    device = _device(redfish=FakeRedfish(data), odm=Aivres())
    assert eventlog.collect(device, "status", None) == [
        'cp-01: "2024-01-01T00:00:00 Warning fan fix"'
    ]


# -- compal ----------------------------------------------------------------
def test_compal_bios_base_patches_sd_and_info():
    from nodetools_runtime.oem.vendors.compal.hgx import Compal
    from nodetools_runtime.oem.vendors.compal.hgx import _BIOS_BASE

    pending = "/redfish/v1/Systems/Self/Bios/SD"
    controls = {"SNC": "Disabled", "IntelVirtualizationTechnology": "Disabled"}
    rf = FakeRedfish({
        pending: {"Attributes": {**_BIOS_BASE["Attributes"], **controls}},
        pending.rsplit("/", 1)[0]: {"Attributes": dict.fromkeys(controls, "Enabled")},
    })
    lines = bios.collect(_device(redfish=rf, odm=Compal()), "base", None)
    assert "/redfish/v1/Systems/Self/Bios/SD" in rf.patches
    assert rf.patches["/redfish/v1/Systems/Self/Bios/SD"]["Attributes"][
        "NumaEnable"
    ] == "Enabled"
    assert lines[-1] == (
        "cp-01: INFO: cycle the node to make the bios settings take effect"
    )


def test_compal_bios_status_filters_and_sorts():
    from nodetools_runtime.oem.vendors.compal.hgx import Compal

    path = "/redfish/v1/Systems/Self/Bios"
    data = {
        path: {
            "Attributes": {
                "BootOrder": "x",
                "MAPIDS": "y",
                "UefiPriorities": "z",
                "NumaEnable": "Enabled",
            }
        }
    }
    device = _device(redfish=FakeRedfish(data), odm=Compal())
    assert bios.collect(device, "status", None) == ["cp-01: NumaEnable=Enabled"]


def test_compal_macs_reads_system_and_manager():
    from nodetools_runtime.oem.vendors.compal.hgx import Compal

    sys_eth = "/redfish/v1/Systems/Self/EthernetInterfaces"
    bmc_eth = "/redfish/v1/Managers/BMC/EthernetInterfaces"
    data = {
        sys_eth: {"Members": [{"@odata.id": sys_eth + "/eth0"}]},
        sys_eth + "/eth0": {"Id": "eth0", "MACAddress": "AA:BB:CC:DD:EE:FF",
                            "UefiDevicePath": "PciRoot"},
        bmc_eth: {"Members": [{"@odata.id": bmc_eth + "/b0"}]},
        bmc_eth + "/b0": {"Id": "b0", "MACAddress": "11:22:33:44:55:66"},
    }
    device = _device(redfish=FakeRedfish(data), odm=Compal())
    assert macs(device, None, None) == [
        "cp-01: eth0\tAA:BB:CC:DD:EE:FF\tPciRoot",
        "cp-01: b0\t11:22:33:44:55:66",
    ]


# -- netweb ----------------------------------------------------------------
def test_netweb_bootorder_system_0():
    from nodetools_runtime.oem.vendors.netweb.hgx import Netweb

    base = "/redfish/v1/Systems/System_0/BootOptions"
    data = {
        base: {"Members": [{"@odata.id": base + "/1"}]},
        base + "/1": {"Id": "Boot0001", "DisplayName": "PXE",
                      "UefiDevicePath": "p"},
        "/redfish/v1/Systems/System_0?$select=Boot/BootOrder": {
            "Boot": {"BootOrder": ["Boot0001"]}
        },
    }
    device = _device(redfish=FakeRedfish(data), odm=Netweb())
    assert bootorder(device, None, None) == ["cp-01: Boot0001,PXE,p"]


def test_netweb_eventlog_sensor_number():
    from nodetools_runtime.oem.vendors.netweb.hgx import Netweb

    path = "/redfish/v1/Chassis/BMC_0/LogServices/Logs/Entries"
    data = {
        path: {
            "Members": [
                {"Created": "2024-01-01T00:00:00", "Severity": "Critical",
                 "SensorType": "Fan", "SensorNumber": 7, "EntryCode": "0x1"}
            ]
        }
    }
    device = _device(redfish=FakeRedfish(data), odm=Netweb())
    assert eventlog.collect(device, "status", None) == [
        "cp-01: 2024-01-01T00:00:00 Critical Fan Sensor_Number:7 0x1"
    ]


def test_netweb_bios_base_patches_system_0():
    from nodetools_runtime.oem.vendors.netweb.hgx import Netweb
    from nodetools_runtime.oem.vendors.netweb.hgx import _BIOS_BASE

    pending = "/redfish/v1/Systems/System_0/Bios/SD"
    controls = {"SNC": "Disabled", "IntelVirtualizationTechnology": "Disabled"}
    rf = FakeRedfish({
        pending: {"Attributes": {**_BIOS_BASE["Attributes"], **controls}},
        pending.rsplit("/", 1)[0]: {"Attributes": dict.fromkeys(controls, "Enabled")},
    })
    bios.collect(_device(redfish=rf, odm=Netweb()), "base", None)
    assert "/redfish/v1/Systems/System_0/Bios/SD" in rf.patches


class Opts:
    def __init__(self, image=None, vm_user=None, vm_password=None):
        self.image = image
        self.vm_user = vm_user
        self.vm_password = vm_password


def _ami_vm_data(manager="BMC_0"):
    managers = "/redfish/v1/Managers"
    virtual = managers + "/{}/VirtualMedia".format(manager)
    return {
        managers: {
            "Members": [
                {"@odata.id": managers + "/{}".format(manager)},
                {"@odata.id": managers + "/HGX_Manager_0"},
            ]
        },
        managers + "/{}".format(manager): {
            "Oem": {"Ami": {"VirtualMedia": {"RMediaStatus": "Enabled"}}}
        },
        virtual: {"Members": [{"@odata.id": virtual + "/CD1"}]},
        virtual + "/CD1": {"Id": "CD1", "ImageName": "x.iso", "Image": None},
    }


def test_vm_ami_status_discovers_bmc_and_interface():
    rf = FakeRedfish(data=_ami_vm_data())
    lines = vm.collect(_device(redfish=rf, odm=oem.get("ami")), "status", None)
    assert lines == [
        "cp-01: BMC_ID=BMC_0, VMI=CD1",
        "cp-01: {",
        'cp-01:   "RMediaStatus": "Enabled"',
        "cp-01: }",
        "cp-01: CD1\tx.iso\tnull",
    ]


def test_vm_nvl_mount_cifs_payload():
    from nodetools_runtime import oem
    rf = FakeRedfish(data=_ami_vm_data())
    path = "/redfish/v1/Managers/BMC_0/VirtualMedia/CD1/Actions/VirtualMedia.InsertMedia"
    vm.collect(_device(redfish=rf, odm=oem.get("gb200")), "mount", Opts(image="smb://h/share/y.iso", vm_user="test-user", vm_password="test-pass"))
    assert rf.posts[path] == {
        "Image": "smb://h/share/y.iso",
        "UserName": "test-user",
        "Password": "test-pass",
        "TransferMethod": "Stream",
        "TransferProtocolType": "CIFS",
        "WriteProtected": True,
    }


def test_vm_nvl_no_interface_message():
    from nodetools_runtime import oem
    rf = FakeRedfish(data=_ami_vm_data())
    rf.data["/redfish/v1/Managers/BMC_0/VirtualMedia"]["Members"] = []
    from nodetools_runtime.errors import CapUnsupported

    with pytest.raises(CapUnsupported, match="No Virtual Media Interface found"):
        vm.collect(_device(redfish=rf, odm=oem.get("gb200")), "mount", Opts(image="smb://h/share/x.iso"))


def test_vm_compal_status_single_line():
    from nodetools_runtime.oem.vendors.compal.hgx import Compal

    rf = FakeRedfish(data=_ami_vm_data("BMC"))
    rf.data["/redfish/v1/Managers/BMC/VirtualMedia/CD1"].update(
        {"Inserted": True, "ConnectedVia": "CIFS", "RedirectionStatus": "Active"}
    )
    lines = vm.collect(_device(redfish=rf, odm=Compal()), "status", None)
    assert lines == [
        "cp-01: RMediaStatus:Enabled,ID:CD1,NAME:x.iso,Image:null,"
        "Inserted:true,ConnectedVia:CIFS,RedirectionStatus:Active"
    ]


def test_vm_compal_insert_posts_cd1():
    from nodetools_runtime.oem.vendors.compal.hgx import Compal

    rf = FakeRedfish(data=_ami_vm_data("BMC"))
    path = "/redfish/v1/Managers/BMC/VirtualMedia/CD1/Actions/VirtualMedia.InsertMedia"
    vm.collect(_device(redfish=rf, odm=Compal()), "insert", Opts(image="smb://h/y.iso"))
    assert rf.posts[path]["Image"] == "smb://h/y.iso"


def test_vm_netweb_enable_then_status():
    from nodetools_runtime.oem.vendors.netweb.hgx import Netweb

    rf = FakeRedfish(data=_ami_vm_data("BMC_0"))
    lines = vm.collect(_device(redfish=rf, odm=Netweb()), "enable", None)
    assert "/redfish/v1/Managers/BMC_0/Actions/Oem/AMIVirtualMedia.EnableRMedia" in rf.posts
    assert lines[-1] == "cp-01: Enabled"


def test_vm_aivres_mount_parses_nfs_uri():
    from nodetools_runtime.oem.vendors.aivres.hgx.models import Aivres

    vmm = "/redfish/v1/Managers/1/VMMService"
    rf = FakeRedfish(data={vmm: {"RemoteMount": {"Protocol": "NFS"}}})
    lines = vm.collect(
        _device(redfish=rf, odm=Aivres()), "mount", Opts(image="nfs://1.2.3.4/isos/z.iso")
    )
    assert rf.posts[vmm + "/RemoteMount"] == {
        "Host": "1.2.3.4",
        "Path": "/isos",
        "Protocol": "NFS",
    }
    assert list(rf.posts) == [vmm + "/RemoteMount", vmm + "/RemoteMediaInsert"]
    assert rf.posts[vmm + "/RemoteMediaInsert"] == {"ImagePath": "NFS/z.iso", "FileType": "File"}
    assert 'cp-01:   "Protocol": "NFS"' in lines


def test_vm_smc_mount_http_payload():
    from nodetools_runtime.oem.vendors.smc.hgx.models import Smc

    path = "/redfish/v1/Managers/1/VirtualMedia/VirtualMedia1/Actions/VirtualMedia.InsertMedia"
    rf = FakeRedfish({path.rsplit("/Actions/", 1)[0]: {"Inserted": False, "Actions": {"#VirtualMedia.InsertMedia": {"target": path}}}})
    vm.collect(_device(redfish=rf, odm=Smc()), "mount", Opts(image="http://h/x.iso"))
    assert rf.posts[path] == {
        "Image": "http://h/x.iso",
        "WriteProtected": True,
        "Inserted": True,
        "TransferProtocolType": "HTTP",
    }


def test_vm_dell_mount_uses_racadm():
    from nodetools_runtime.oem.vendors.dell.hgx import Dell

    class FakeDell(Dell):
        def __init__(self):
            self.calls = []
            self.enabled = False

        def _racadm(self, device, *args):
            self.calls.append(args)
            if args[0] == "get":
                return "Enable=" + ("1" if self.enabled else "0")
            if args[0] == "set":
                self.enabled = True
            return "Remote Image is now Configured" if args[0] == "remoteimage" else "Enabled"

    odm = FakeDell()
    image = "https://images.example.test/site/custom.iso"
    lines = vm.collect(_device(redfish=FakeRedfish(), odm=odm), "mount", Opts(image=image))
    assert odm.calls == [
        ("get", "iDRAC.VirtualMedia.Enable"),
        ("set", "iDRAC.VirtualMedia.Enable", "1"),
        ("get", "iDRAC.VirtualMedia.Enable"),
        ("remoteimage", "-c", "-l", image),
    ]
    assert lines == ["cp-01: Enabled", "cp-01: Remote Image is now Configured"]
    vm.collect(_device(redfish=FakeRedfish(), odm=odm), "eject", None)
    assert odm.calls[-1] == ("remoteimage", "-d")
    odm._racadm = lambda *args: "Enable=Enabled"
    assert odm.vm_prepare(None, None) == []


@pytest.mark.parametrize("action", ["mount", "insert"])
def test_vm_rejects_missing_image_before_inventory(action, capsys):
    from nodetools_runtime import cli

    assert cli.main(["nodevm", "-i", "/nonexistent-inventory", "cp-01", action]) == 1
    assert "requires an explicit image URL" in capsys.readouterr().err


@pytest.mark.parametrize("action", ["stop", "eject"])
def test_vm_optional_url(action, capsys):
    from nodetools_runtime import cli
    from nodetools_runtime.errors import CapUnsupported
    from nodetools_runtime.oem.vendors.netweb.hgx import Netweb

    assert cli.main(["nodevm", "-i", "/nonexistent-inventory", "cp-01", action]) == 1
    assert "requires an explicit image URL" not in capsys.readouterr().err
    path = "/redfish/v1/Managers/BMC_0/VirtualMedia"
    a, b = path + "/CD1", path + "/CD2"
    data = {path: {"Members": [{"@odata.id": a}, {"@odata.id": b}]},
            a: {"Inserted": False}, b: {"Inserted": False}}
    rf = FakeRedfish(data=data)
    device = _device(redfish=rf, odm=Netweb())
    vm.collect(device, action, None)
    data[a].update(Inserted=True, Image="smb://host/share/one.iso")
    data[b].update(Inserted=True, Image="smb://host/share/two.iso")
    with pytest.raises(CapUnsupported, match="Multiple"):
        vm.collect(device, action, None)
    data[b] = {"Inserted": False}
    data[path]["Members@odata.count"] = 3
    with pytest.raises(CapUnsupported, match="Incomplete"):
        vm.collect(device, action, None)
    assert not rf.posts
    data[path]["Members@odata.count"] = 2
    vm.collect(device, action, None)
    assert list(rf.posts) == [a + "/Actions/VirtualMedia.EjectMedia"]


def test_vm_netweb_mount_uses_only_explicit_smb_address():
    from nodetools_runtime.oem.vendors.netweb.hgx import Netweb

    rf = FakeRedfish(data=_ami_vm_data("BMC_0"))
    image = "smb://images.example.test/custom/unique.iso"
    vm.collect(_device(redfish=rf, odm=Netweb()), "mount", Opts(image=image))
    insert, = rf.posts
    assert not any(path.endswith("AMIVirtualMedia.EnableRMedia") for path in rf.posts)
    assert insert.endswith("VirtualMedia.InsertMedia")
    payload = rf.posts[insert]
    assert payload["Image"] == image
    assert "UserName" not in payload and "Password" not in payload


def test_vm_netweb_stop_targets_only_matching_image():
    from nodetools_runtime.errors import NodetoolsError
    from nodetools_runtime.oem.vendors.netweb.hgx import Netweb

    virtual = "/redfish/v1/Managers/BMC_0/VirtualMedia"
    data = _ami_vm_data("BMC_0")
    image = "smb://images.example.test/custom/unique.iso"
    data[virtual]["Members"].append({"@odata.id": virtual + "/CD2"})
    data[virtual + "/CD1"].update(Image=image)
    data[virtual + "/CD2"] = {"Image": "smb://other.example.test/custom/unique.iso"}
    rf = FakeRedfish(data=data)
    device = _device(redfish=rf, odm=Netweb())
    with pytest.raises(NodetoolsError, match="no mounted Netweb image"):
        vm.collect(device, "stop", Opts(image="smb://wrong.example.test/custom/unique.iso"))
    assert not rf.posts
    vm.collect(device, "stop", Opts(image=image))
    assert list(rf.posts) == [virtual + "/CD1/Actions/VirtualMedia.EjectMedia"]


def test_vm_compal_stop_uses_requested_filename(monkeypatch):
    import types
    import requests

    from nodetools_runtime.oem.vendors.compal.hgx import Compal

    calls = []

    class Session:
        def post(self, url, **kwargs):
            calls.append((url, kwargs))
            return types.SimpleNamespace(
                json=lambda: {"CSRFToken": "test-token"},
                text="stopped",
                raise_for_status=lambda: None,
            )

        def close(self):
            pass

    monkeypatch.setattr(requests, "Session", Session)
    device = _device(redfish=FakeRedfish(), odm=Compal())
    vm.collect(device, "stop", Opts(image="smb://images.example.test/share/custom%20boot.iso"))
    url, request = calls[-1]
    assert url.endswith("/stop-media")
    assert request["json"]["image_name"] == "custom boot.iso"


@pytest.mark.parametrize("action", ["mount", "insert"])
def test_vm_failed_enable_does_not_insert(action):
    from nodetools_runtime.errors import TransportError
    from nodetools_runtime.oem.vendors.compal.hgx import Compal

    class RefusedRedfish(FakeRedfish):
        def post(self, path, body):
            self.posts[path] = body
            return 503, {"error": {}}

    rf = RefusedRedfish(data=_ami_vm_data("BMC"))
    rf.data["/redfish/v1/Managers/BMC"]["Oem"]["Ami"]["VirtualMedia"]["RMediaStatus"] = "Disabled"
    with pytest.raises(TransportError, match="HTTP 503"):
        vm.collect(_device(redfish=rf, odm=Compal()), action, Opts(image="smb://h/share/x.iso"))
    assert len(rf.posts) == 1
    assert next(iter(rf.posts)).endswith("AMIVirtualMedia.EnableRMedia")


def test_shared_redfish_reads_the_selected_infrastructure_resources():
    from nodetools_runtime.errors import CapUnsupported

    switch = "/redfish/v1/Systems/Fabric2"
    shelf = "/redfish/v1/Chassis/Shelf3"
    manager = "/redfish/v1/Managers/PowerControl"
    services = manager + "/LogServices"
    log = services + "/Events"
    rf = FakeRedfish({
        "/redfish/v1/Systems": {"Members": [
            {"@odata.id": "/redfish/v1/Systems/Compute1"}, {"@odata.id": switch},
        ]},
        switch: {"PowerState": "On"},
        shelf: {"SerialNumber": "S3", "PowerState": "On"},
        manager: {"LogServices": {"@odata.id": services}},
        services: {"Members": [{"@odata.id": log}]},
        log: {"Entries": {"@odata.id": log + "/Entries"}},
        log + "/Entries": {"Members": [{"Created": "now", "Severity": "OK", "Message": "test"}]},
    })
    sw = model.Device(Host("sw", groups=["nvswitch"]), lambda _: rf)
    sw.odm = oem.for_device(sw)
    with pytest.raises(CapUnsupported, match="system_id"):
        power.collect(sw, "status", None)
    sw.vars["system_id"] = "Fabric2"
    assert power.collect(sw, "status", None) == ["sw: On"]
    with pytest.raises(CapUnsupported, match="no verified"):
        power.collect(sw, "cycle", None)

    ps = model.Device(Host("shelf", groups=["powershelf"], variables={
        "chassis_id": "Shelf3", "manager_id": "PowerControl", "oem": "liteon",
    }), lambda _: rf)
    ps.odm = oem.for_device(ps)
    assert power.collect(ps, "status", None) == ["shelf: S3,On"]
    assert eventlog.collect(ps, "status", None) == ["shelf: now OK test"]
    with pytest.raises(CapUnsupported, match="uses status"):
        eventlog.collect(ps, "bmc", None)
    for device in (sw, ps):
        with pytest.raises(CapUnsupported, match="only available for compute trays"):
            eventlog.collect(device, "hmc", None)
    with pytest.raises(CapUnsupported, match="no verified"):
        eventlog.collect(ps, "clear", None)
    assert not rf.posts

    target = log + "/Actions/LogService.ClearLog"
    rf.data[log]["Actions"] = {"#LogService.ClearLog": {"target": target}}
    calls = []

    def clear(path, body):
        calls.append((path, body))
        return 204, None

    rf.post = clear
    assert eventlog.collect(ps, "clear", None) == ["shelf: Event log cleared (HTTP 204)"]
    assert calls == [(target, {})]

    rf.data[log]["Actions"]["#LogService.ClearLog"]["target"] = "https://other.example" + target
    with pytest.raises(CapUnsupported, match="no verified"):
        eventlog.collect(ps, "clear", None)
    assert calls == [(target, {})]


def test_infrastructure_firmware_follows_redfish_service_links():
    update = "/redfish/v1/UpdateService"
    firmware = update + "/FirmwareInventory"
    path = firmware + "/Controller"
    rf = FakeRedfish({
        "/redfish/v1": {"UpdateService": {"@odata.id": update}},
        update: {"FirmwareInventory": {"@odata.id": firmware}},
        firmware: {"Members": [{"@odata.id": path}]},
        path: {"Id": "Controller", "Version": "1.2"},
    })
    device = model.Device(Host("shelf", groups=["powershelf"]), lambda _: rf)
    device.odm = oem.for_device(device)
    assert inventory.collect(device, None, None) == ["shelf: Controller  1.2"]


@pytest.mark.parametrize("maker, product, ident", [
    ("Dell", "HGX B300", "System.Embedded.1"),
    ("Lenovo", "GB300 NVL72", "System_0"),
    ("HPE", "GB300 NVL72", "System_0"),
    ("NVIDIA", "GB200 NVL72", "System_0"),
])
def test_documented_redfish_power_state_routes(maker, product, ident):
    system = "/redfish/v1/Systems/" + ident
    device = _device(redfish=FakeRedfish({system: {"PowerState": "Off"}}))
    device.identity = {"manufacturer": maker, "model": product}
    device.odm = oem.for_device(device)
    assert power.collect(device, None, None) == ["cp-01: Off"]
    assert not device.ipmi.calls


@pytest.mark.parametrize("maker, product, ident, discover", [
    ("HPE", "ProLiant Compute XD685", "1", False),
    ("Cisco", "UCSC-C880A-M8", "DGX", False),
    ("HPE", "Compute XD690", "XD690-host", True),
    ("HPE", "GB200 NVL72", "System_0", False),
    ("HPE", "GB300 NVL72", "System_0", False),
    ("Dell Inc.", "PowerEdge XE9712", "System_0", True),
    ("Dell Inc.", "PowerEdge XE9712", "System.Embedded.1", True),
    ("Supermicro", "SRS-GB300-NVL72", "TrayA", True),
    ("Wiwynn", "GB200 NVL72", "TrayB", True),
    ("Aivres", "KRS8000V3", "TrayC", True),
    ("Aivres", "KRS8500V3", "TrayD", True),
    ("KAYTUS", "GB300 NVL72", "TrayE", True),
])
def test_partner_compute_power_uses_platform_specific_read_routes(maker, product, ident, discover):
    systems = "/redfish/v1/Systems"
    host = systems + "/" + ident
    members = [{"@odata.id": host}]
    if not discover:
        members.insert(0, {"@odata.id": systems + "/GPU-baseboard"})
    rf = FakeRedfish({systems: {"Members": members}, host: {"PowerState": "On"}})
    device = _device(redfish=rf)
    device.identity = {"manufacturer": maker, "model": product}
    device.odm = oem.for_device(device)
    assert power.collect(device, "status", None) == ["cp-01: On"]
    assert not rf.posts and not rf.patches and not device.ipmi.calls


def test_wistron_nvl_retains_its_existing_adapter():
    from nodetools_runtime.oem.vendors.wistron.nvl.common import Wistron

    device = _device()
    device.identity = {"manufacturer": "Wistron", "model": "GB300 NVL72"}
    adapter = oem.for_device(device, "fan")
    from nodetools_runtime.oem.vendors.wistron.nvl.gb300.compute_tray import WistronGb300
    assert type(adapter) is WistronGb300
    assert adapter.fan_profile == "wistron-nvl"


@pytest.mark.parametrize("product", ["DGX B200", "DGX B300"])
def test_dgx_blackwell_bootorder_uses_active_order_before_settings(product):
    system = "/redfish/v1/Systems/DGX"
    options = system + "/BootOptions"
    active = system + "?$select=Boot/BootOrder"
    rf = FakeRedfish({
        options: {
            "Members": [
                {"Id": "0004", "DisplayName": "Local disk", "UefiDevicePath": "disk"},
                {"Id": "000F", "DisplayName": "PXE IPv4", "UefiDevicePath": "network"},
            ],
        },
        active: {"Boot": {}},
        system + "/SD": {"Boot": {"BootOrder": ["Boot000F", "Boot0004"]}},
    })
    device = _device(redfish=rf)
    device.identity = {"manufacturer": "NVIDIA", "model": product}
    device.odm = oem.for_device(device)
    assert bootorder(device, None, None) == [
        "cp-01: 000F,PXE IPv4,network", "cp-01: 0004,Local disk,disk",
    ]
    rf.data[active]["Boot"]["BootOrder"] = ["Boot0004", "Boot000F"]
    assert bootorder(device, None, None)[0] == "cp-01: 0004,Local disk,disk"
    assert not rf.posts and not rf.patches


def test_generic_nvl_reads_boot_bios_and_macs():
    system = "/redfish/v1/Systems/OEM-Tray"
    rf = FakeRedfish({
        "/redfish/v1/Systems": {"Members": [{"@odata.id": system}]},
        system: {
            "Boot": {"BootOrder": ["Boot0002", "Boot0001"]},
            "Bios": {"@odata.id": system + "/Bios"},
            "EthernetInterfaces": {"@odata.id": system + "/EthernetInterfaces"},
        },
        system + "/Bios": {
            "Attributes": {"Mode": "Default"},
            "@Redfish.Settings": {"SettingsObject": {"@odata.id": system + "/Bios/Pending"}},
        },
        system + "/Bios/Pending": {"Attributes": {"Mode": "Custom"}},
        system + "/EthernetInterfaces": {
            "Members": [{"Id": "eth0", "MACAddress": "00:11:22:33:44:55"}],
        },
    })
    device = _device(redfish=rf)
    device.identity = {"manufacturer": "Unregistered Vendor", "model": "GB300 NVL72"}
    device.odm = oem.for_device(device)
    assert bios.collect(device, None, None) == ['cp-01: Mode="Default"']
    assert bios.collect(device, "pending", None) == ['cp-01: Mode="Custom"']
    assert bootorder(device, None, None) == ["cp-01: Boot0002", "cp-01: Boot0001"]
    assert macs(device, None, None) == ["cp-01: eth0,00:11:22:33:44:55"]
    assert not rf.posts and not rf.patches


def test_inventory_views_from_cli(monkeypatch, tmp_path, capsys):
    from nodetools_runtime import cli
    from nodetools_runtime.core import runtime

    path = tmp_path / "inventory.ini"
    path.write_text(DEFAULTS + "[compute]\ncp-01 host=192.0.2.1 system_id=Tray\n")
    system = "/redfish/v1/Systems/Tray"
    rf = FakeRedfish({
        system: {"SerialNumber": "TRAY-123"},
        system + "/Processors": {
            "Members": [{"Id": "GPU0", "ProcessorType": "GPU", "SerialNumber": "GPU-1",
                         "UUID": "u01", "PartNumber": "PN42"}],
        },
        "/redfish/v1/TaskService/Tasks": {
            "Members": [{"Id": "9", "TaskState": "Completed", "TaskStatus": "OK"}],
        },
    })
    monkeypatch.setattr(runtime, "build_device", lambda host, options: model.Device(host, lambda _: rf))
    for option, expected in (
        ("--details", "serial=TRAY-123"), ("--gpu", "GPU0 serial=GPU-1"),
        ("--gpu-identity", "GPU0 serial=GPU-1 uuid=u01 part=PN42"),
        ("--tasks", "9 Completed OK"),
    ):
        assert cli.main(["nodeinventory", "-i", str(path), option]) == 0
        output = capsys.readouterr().out
        assert expected in output
        if option == "--gpu":
            assert "uuid=" not in output and "part=" not in output


def test_smc_netboot_status_is_read_only_and_pxe_stages_without_reset():
    from nodetools_runtime.oem.vendors.smc.hgx.models import Smc

    path = "/redfish/v1/Systems/1/Oem/Supermicro/FixedBootOrder"
    rf = FakeRedfish({"/redfish/v1/Systems/1": {"Id": "1"},
                      path: {"FixedBootOrder": ["UEFI Hard Disk", "UEFI Network"],
                             "UEFINetwork": ["UEFI PXE IPv4 NIC"]}})
    device = _device(redfish=rf, odm=Smc())
    assert "UEFI PXE IPv4 NIC" in netboot.collect(device, None, None)[0]
    assert not rf.posts and not rf.patches
    assert "staged" in netboot.collect(device, "pxe", None)[0]
    assert rf.patches[path] == {"FixedBootOrder": ["UEFI Network", "UEFI Hard Disk"]}
    assert not rf.posts


def test_smc_fan_and_power_write_use_advertised_values():
    from nodetools_runtime.oem.vendors.smc.hgx.models import Smc

    system = "/redfish/v1/Systems/1"
    info = system + "/ResetActionInfo"
    target = system + "/Actions/ComputerSystem.Reset"
    fan = "/redfish/v1/Managers/1/Oem/Supermicro/FanMode"
    rf = FakeRedfish({
        system: {"Actions": {"#ComputerSystem.Reset": {"target": target, "@Redfish.ActionInfo": info}}},
        info: {"Parameters": [{"Name": "ResetType", "AllowableValues": ["PowerCycle"]}]},
        fan: {"Mode@Redfish.AllowableValues": ["FullSpeed", "Optimal"]},
    })
    device = _device(redfish=rf, odm=Smc())
    assert device.odm.fan_control(device, "auto") == "ok"
    assert rf.patches[fan] == {"Mode": "Optimal"}
    assert power.collect(device, "cycle", None) == ["cp-01: Accepted PowerCycle"]
    assert rf.posts[target] == {"ResetType": "PowerCycle"}


@pytest.mark.parametrize("maker, product, attr, current, changes, suffix", [
    ("Supermicro", "SYS-822GS-NB3RT", "QuietBoot=false", {"QuietBoot": True}, {"QuietBoot": False}, "/SD"),
    ("KAYTUS", "KR9288-X3-A0-F0-01", "Cpu.X=Disabled", {"Cpu": {"X": "Enabled"}}, {"Cpu": {"X": "Disabled"}}, "/Settings"),
])
def test_hgx_b300_bios_settings_are_staged(maker, product, attr, current, changes, suffix):
    from types import SimpleNamespace

    path = "/redfish/v1/Systems/1/Bios"
    rf = FakeRedfish({
        path: {
            "Attributes": current,
            "@Redfish.Settings": {"SettingsObject": {"@odata.id": path + suffix}},
        },
        path + suffix: {"Attributes": {}},
    })
    device = _device(redfish=rf)
    device.identity = {"model": product, "manufacturer": maker}
    device.odm = oem.for_device(device)
    assert model.generation_for(device) == "b300"
    assert "staged" in bios.collect(device, None, SimpleNamespace(bios_updates=[attr]))[0]
    assert rf.patches == {path + suffix: {"Attributes": changes}}
    assert not rf.posts and not device.ipmi.calls


def test_wistron_bios_set_uses_selected_system_settings_without_reset():
    from types import SimpleNamespace

    path = "/redfish/v1/Systems/selected/Bios"
    settings = path + "/Settings"
    rf = FakeRedfish({
        path: {
            "Attributes": {"PXE_Boot_Wait_Time": 0},
            "@Redfish.Settings": {"SettingsObject": {"@odata.id": settings}},
        },
        settings: {"Attributes": {"PXE_Boot_Wait_Time": 1}},
    })
    device = _device(redfish=rf, odm=oem.get("wistron"))
    device.vars["system_id"] = "selected"

    options = SimpleNamespace(bios_updates=["PXE_Boot_Wait_Time=1"])
    assert "staged" in bios.collect(device, None, options)[0]
    assert rf.patches == {settings: {"Attributes": {"PXE_Boot_Wait_Time": 1}}}
    assert bios.collect(device, "status", None) == ["cp-01:PXE_Boot_Wait_Time=0"]
    assert bios.collect(device, "pending", None) == ["cp-01:PXE_Boot_Wait_Time=1"]
    assert not rf.posts and not device.ipmi.calls


def test_smc_psu_scopes_to_primary_chassis_and_merges_same_serial():
    from nodetools_runtime.caps import psu
    from nodetools_runtime.oem.vendors.smc.hgx.models import Smc

    path = "/redfish/v1/Chassis/1"
    collection = path + "/PowerSubsystem/PowerSupplies"
    rf = FakeRedfish({
        collection: {"Members": [{"@odata.id": collection + "/1"}]},
        collection + "/1": {"Id": "1", "SerialNumber": "P1"},
        path + "/Power": {"PowerSupplies": [{"MemberId": "0", "SerialNumber": "P1", "PowerInputWatts": 15}]},
    })
    rows = psu.collect(_device(redfish=rf, odm=Smc()))
    assert len(rows) == 1
    assert (rows[0]["id"], rows[0]["input_watts"]) == ("1", 15)


def test_kr9288_host_mac_from_network_device_function():
    from nodetools_runtime.oem.vendors.kaytus.hgx.kr9288_x3 import KaytusKr9288

    adapters = "/redfish/v1/Chassis/1/NetworkAdapters"
    card = adapters + "/card"
    functions = card + "/NetworkDeviceFunctions"
    function = functions + "/eth0"
    rf = FakeRedfish({
        adapters: {"Members": [{"@odata.id": card, "Slot": "slot 1"}]},
        "/redfish/v1/Managers/1/EthernetInterfaces": {"Members": []},
        card: {"Oem": {"Public": {"CardModel": "CX8", "NetworkPorts": []}}},
        functions: {"Members": [{"@odata.id": function}]},
        function: {"Id": "eth0", "Ethernet": {"PermanentMACAddress": "00:11:22:33:44:55"}},
    })
    rows = macs(_device(redfish=rf, odm=KaytusKr9288()), None, None)
    assert len(rows) == 1 and "00:11:22:33:44:55" in rows[0]


def test_kr9288_stages_one_time_pxe_without_reset():
    from nodetools_runtime.oem.vendors.kaytus.hgx.kr9288_x3 import KaytusKr9288

    system = "/redfish/v1/Systems/1"
    rf = FakeRedfish({system: {"Boot": {"BootSourceOverrideTarget@Redfish.AllowableValues": ["Pxe"]}}})
    device = _device(redfish=rf, odm=KaytusKr9288())
    assert "One-time" in netboot.collect(device, "pxe", None)[0]
    assert rf.patches[system] == {"Boot": {"BootSourceOverrideEnabled": "Once", "BootSourceOverrideTarget": "Pxe"}}
    assert not rf.posts


def test_smc_media_eject_falls_back_to_detach_on_missing_action():
    from nodetools_runtime.oem.vendors.smc.hgx.models import Smc

    virtual = "/redfish/v1/Managers/1/VirtualMedia"
    slot = virtual + "/VirtualMedia1"
    action = slot + "/Actions/VirtualMedia.EjectMedia"
    rf = FakeRedfish({virtual: {"Members": [{"@odata.id": slot}]},
                      slot: {"Image": "http://example.test/test.iso", "Inserted": False}},
                     post={action: (404, {})})
    device = _device(redfish=rf, odm=Smc())
    assert "Detached" in vm.collect(device, "eject", None)[0]
    assert rf.patches == {slot: {"Inserted": False}}
    assert "inserted=false" in vm.collect(device, None, None)[0]


def test_smc_media_stop_only_detaches_the_matching_url():
    from types import SimpleNamespace

    from nodetools_runtime.errors import CapUnsupported
    from nodetools_runtime.oem.vendors.smc.hgx.models import Smc

    collection = "/redfish/v1/Managers/1/VirtualMedia"
    slot = collection + "/VirtualMedia1"
    image = "http://example.test/test.iso"
    rf = FakeRedfish({collection: {"Members": [{"@odata.id": slot}]},
                      slot: {"Image": image, "Inserted": False}})
    device = _device(redfish=rf, odm=Smc())
    with pytest.raises(CapUnsupported, match="matches"):
        vm.collect(device, "stop", SimpleNamespace(image=image + "x"))
    assert not rf.patches
    assert "Detached" in vm.collect(device, "stop", SimpleNamespace(image=image))[0]
    assert rf.patches == {slot: {"Inserted": False}}


@pytest.mark.parametrize("state, inserted, error", [
    ("Completed", True, None),
    ("Completed", False, "did not report inserted"),
    ("Exception", False, "File Not Found"),
])
def test_smc_mount_checks_async_task_and_inserted_state(state, inserted, error):
    from types import SimpleNamespace

    from nodetools_runtime.errors import TransportError
    from nodetools_runtime.oem.vendors.smc.hgx.models import Smc

    slot = "/redfish/v1/Managers/1/VirtualMedia/VirtualMedia1"
    action = slot + "/Actions/VirtualMedia.InsertMedia"
    task = "/redfish/v1/TaskService/Tasks/4"
    rf = FakeRedfish(
        data={task: {"TaskState": state, "Messages": [{"Message": "File Not Found"}]},
              slot: {"Inserted": inserted, "Actions": {"#VirtualMedia.InsertMedia": {"target": action}}}},
        post={action: (202, {"@odata.id": task})},
    )
    device = _device(redfish=rf, odm=Smc())
    options = SimpleNamespace(image="http://example.test/test.iso")
    if error:
        with pytest.raises(TransportError, match=error):
            vm.collect(device, "mount", options)
    else:
        assert vm.collect(device, "mount", options) == ["cp-01: Media inserted"]


def test_liteon_psu_inventory_uses_hardware_ids_when_software_records_lack_versions():
    from nodetools_runtime.subjects import inventory

    firmware = inventory.FIRMWARE
    missing = firmware + "/FW_PSU_6"
    manager = firmware + "/FW_PMC"
    supplies = "/redfish/v1/Chassis/powershelf/PowerSubsystem/PowerSupplies"
    module = supplies + "/5"
    update_service = "/redfish/v1/UpdateService"
    rf = FakeRedfish({
        "/redfish/v1": {"UpdateService": {"@odata.id": update_service}},
        update_service: {"FirmwareInventory": {"@odata.id": firmware}},
        firmware: {"Members": [{"@odata.id": missing}, {"@odata.id": manager}]},
        missing: {"Id": "FW_PSU_6", "Version": "null"},
        manager: {"Id": "FW_PMC", "Version": "3.2.9"},
        supplies: {"Members": [{"@odata.id": module}]},
        module: {"Id": "5", "FirmwareVersion": "0x1 / 0x1"},
    })
    host = Host("shelf", groups=["powershelf"], variables={"oem": "liteon"})
    device = model.Device(host, lambda _: rf)
    device.odm = oem.for_device(device)

    traced = []
    rf.debug_label = host.name
    rf.trace_source = lambda *args: traced.append(args)
    rows = inventory.collect(device, None, None)
    assert traced == [("FW_PMC", manager, "Version"), ("PSU_5", module, "FirmwareVersion")]
    assert [line.split() for line in rows] == [
        ["shelf:", "FW_PMC", "3.2.9"], ["shelf:", "PSU_5", "0x1", "/", "0x1"],
    ]
    generic = model.Device(Host("generic", groups=["powershelf"]), lambda _: rf)
    generic.odm = oem.for_device(generic)
    assert inventory.collect(generic, None, None)[0].split() == ["generic:", "FW_PSU_6", "null"]

    del rf.data[supplies]
    assert inventory.collect(device, None, None)[0].split() == ["shelf:", "FW_PSU_6", "N/A"]


def test_delta_powershelf_uses_documented_read_only_inventory_fallback():
    from nodetools_runtime.errors import CapUnsupported

    manager = "/redfish/v1/Managers/PMC_0"
    supplies = "/redfish/v1/Chassis/chassis/PowerSubsystem/PowerSupplies"
    supply = supplies + "/1"
    service = "/redfish/v1/UpdateService"
    firmware = service + "/FirmwareInventory"
    standard = firmware + "/FW_PMC_primary"
    rf = FakeRedfish({
        "/redfish/v1": {"UpdateService": {"@odata.id": service}},
        service: {},
        manager: {"Id": "PMC_0", "FirmwareVersion": "3.2.4"},
        supplies: {"Members": [{"@odata.id": supply}]},
        supply: {"Id": "1", "FirmwareVersion": "01050105"},
    })
    device = model.Device(Host("shelf", groups=["powershelf"]), lambda _: rf)
    device.identity = {"manufacturer": "Delta Electronics"}
    device.odm = oem.for_device(device)
    assert inventory.collect(device, None, None) == [
        "shelf: PMC_0  3.2.4",
        "shelf: PSU_1  01050105",
    ]
    with pytest.raises(CapUnsupported, match="no verified"):
        eventlog.collect(device, "clear", None)
    assert not rf.posts

    rf.data[service]["FirmwareInventory"] = {"@odata.id": firmware}
    rf.data[firmware] = {"Members": [{"@odata.id": standard}]}
    rf.data[standard] = {"Id": "FW_PMC_primary", "Version": "3.2.3"}
    assert inventory.collect(device, None, None) == ["shelf: FW_PMC_primary  3.2.3"]


@pytest.mark.parametrize("identity, vendor", [
    ({"manufacturer": "Megmeet"}, "megmeet"),
    ({"manufacturer": "Flex"}, "flex"),
    ({"model": "NVD-P-0000ADT00"}, "flex"),
])
def test_powershelf_oem_recognition_uses_standard_adapter(identity, vendor):
    from nodetools_runtime.oem.redfish import RedfishDiscovery

    device = model.Device(Host("shelf", groups=["powershelf"]))
    device.identity = identity
    assert model.odm_for(device) == vendor
    adapter = oem.for_device(device)
    assert isinstance(adapter, RedfishDiscovery)
    assert type(adapter).__module__ == 'nodetools_runtime.oem.vendors.smc.nvl.gb300.powershelf'


@pytest.mark.parametrize("pending_snc", ["Disabled", "Enabled", None])
def test_smc_b300_bios_base_reports_pending_without_rebooting(pending_snc):
    from nodetools_runtime.errors import CapUnsupported, TransportError

    system = "/redfish/v1/Systems/1"
    pending = system + "/Bios/SD"
    rf = FakeRedfish({
        system + "/Bios": {"Attributes": {
            "SNC": "Enabled", "IntelVirtualizationTechnology": "Enabled",
        } if pending_snc is not None else {}},
        pending: {"Attributes": {
            "SNC": pending_snc, "IntelVirtualizationTechnology": "Disabled",
        }},
    })
    device = _device(redfish=rf)
    device.identity = {"model": "SYS-822GS-NB3RT", "manufacturer": "Supermicro"}
    device.odm = oem.for_device(device)
    if pending_snc is None:
        with pytest.raises(CapUnsupported, match="BMC did not report active BIOS fields"):
            bios.collect(device, "base", None)
        assert not rf.posts and not rf.patches
        return
    if pending_snc == "Disabled":
        lines = bios.collect(device, "base", None)
        assert "SNC=Disabled" in lines[0]
        assert "then power-cycle" in lines[-1]
        assert not rf.patches
    else:
        with pytest.raises(TransportError, match="readback did not match: SNC"):
            bios.collect(device, "base", None)
        assert rf.patches[pending]["Attributes"]["SNC"] == "Disabled"
    assert not rf.posts
    assert not device.ipmi.calls


@pytest.mark.parametrize("has_snc", [True, False])
def test_standard_bios_base_requires_both_controls(has_snc):
    from nodetools_runtime.errors import CapUnsupported

    system = "/redfish/v1/Systems/1"
    active = system + "/Bios"
    pending = active + "/Settings"
    current = {"VirtualizationTechnology": True}
    if has_snc:
        current["SubNumaCluster"] = "Enabled"
    expected = {"VirtualizationTechnology": False, "SubNumaCluster": "Disabled"}
    rf = FakeRedfish({
        "/redfish/v1/Systems": {"Members": [{"@odata.id": system}]},
        system: {"Bios": {"@odata.id": active}},
        active: {"Attributes": current, "@Redfish.Settings": {
            "SettingsObject": {"@odata.id": pending},
        }},
        pending: {"Attributes": expected},
    })
    device = _device(redfish=rf)
    if has_snc:
        assert "staged and verified" in bios.collect(device, "base", None)[0]
        assert rf.patches == {pending: {"Attributes": expected}}
    else:
        with pytest.raises(CapUnsupported, match="cannot verify BIOS controls for SNC"):
            bios.collect(device, "base", None)
        assert not rf.patches
    assert not rf.posts and not device.ipmi.calls


def test_wistron_pending_uses_settings_object():
    active = "/redfish/v1/Systems/system/Bios"
    pending = active + "/Settings"
    rf = FakeRedfish({
        active: {
            "Attributes": {"Language": "English"},
            "@Redfish.Settings": {"SettingsObject": {"@odata.id": pending}},
        },
        pending: {"Attributes": {"Language": "French"}},
    })
    device = _device(redfish=rf, odm=oem.get("wistron"))
    assert bios.collect(device, "status", None) == ["cp-01:Language=English"]
    assert bios.collect(device, "pending", None) == ["cp-01:Language=French"]
    assert not rf.posts and not rf.patches


def test_wistron_uses_host_system_for_netboot_and_virtual_media():
    from nodetools_runtime.errors import CapUnsupported

    systems = "/redfish/v1/Systems"
    system = systems + "/system"
    media = system + "/VirtualMedia"
    rf = FakeRedfish({
        systems: {"Members": [{"@odata.id": systems + "/HGX_Baseboard_0"}, {"@odata.id": system}]},
        system: {
            "Boot": {"BootOrder": ["Boot0001"]},
            "VirtualMedia": {"@odata.id": media},
        },
        system + "/BootOptions?$expand=.": {
            "Members": [{
                "@odata.id": system + "/BootOptions/Boot0001",
                "BootOptionReference": "Boot0001",
                "DisplayName": "UEFI PXE IPv4",
            }],
        },
        media: {"Members": [{"@odata.id": media + "/CD1"}]},
        media + "/CD1": {"Id": "CD1", "Inserted": False},
    })
    device = _device(redfish=rf, odm=oem.get("wistron"))
    assert netboot.system_path(device) == system
    assert any("PXE IPv4" in line for line in netboot.collect(device, "status", None))
    assert vm.collect(device, "status", None) == ["cp-01: CD1\tinserted=False\timage=-"]
    with pytest.raises(CapUnsupported, match="unsupported"):
        vm.collect(device, "enable", None)
    assert not rf.posts and not rf.patches
    device.vars["system_id"] = "selected"
    assert netboot.system_path(device) == systems + "/selected"


@pytest.mark.parametrize("kind, mount_hint", [("ReadTimeout", True), ("ConnectTimeout", False)])
def test_cifs_mount_only_suggests_smb_check_on_response_timeout(kind, mount_hint):
    from types import SimpleNamespace

    import requests

    from nodetools_runtime.errors import TransportError

    def post(path, body):
        try:
            raise getattr(requests.exceptions, kind)("request timed out")
        except requests.exceptions.RequestException as exc:
            raise TransportError(str(exc)) from exc

    device = SimpleNamespace(name="cp-01", redfish=SimpleNamespace(post=post))
    body = {"Image": "smb://images.example.test/share/test.iso", "Password": "example-secret"}
    with pytest.raises(TransportError) as error:
        vm.post(device, "/Actions/VirtualMedia.InsertMedia", body)

    message = str(error.value)
    assert "request timed out" in message
    assert "example-secret" not in message
    if mount_hint:
        assert "waiting for the BMC to respond to the CIFS mount request" in message
        assert "nodevm cp-01 status" in message
        assert "images.example.test on TCP 445" in message
    else:
        assert message == "request timed out"


def test_wistron_mount_and_eject_discovered_cifs_slot(monkeypatch):
    from nodetools_runtime.errors import CapUnsupported

    system = "/redfish/v1/Systems/system"
    media = system + "/VirtualMedia"
    busy, free = media + "/0", media + "/1"
    image = "smb://images.example.test/isos/probe.iso"
    insert = free + "/Actions/VirtualMedia.InsertMedia"
    eject = free + "/Actions/VirtualMedia.EjectMedia"
    state = {
        "Inserted": False,
        "Actions": {
            "#VirtualMedia.InsertMedia": {"target": insert},
            "#VirtualMedia.EjectMedia": {"target": eject},
        },
    }
    rf = FakeRedfish({
        system: {"VirtualMedia": {"@odata.id": media}},
        media: {"Members": [{"@odata.id": busy}, {"@odata.id": free}]},
        busy: {"Inserted": True, "Image": "smb://images.example.test/isos/other.iso"},
        free: state,
    })
    post = rf.post

    def post_and_update(path, payload, timeout=None):
        result = post(path, payload, timeout)
        if path == insert:
            state.update(Inserted=True, Image=(image[len("smb://"):] if image.startswith("smb://") else image))
        elif path == eject:
            state.update(Inserted=False, Image=None)
        return result

    monkeypatch.setattr(rf, "post", post_and_update)
    device = _device(redfish=rf, odm=oem.get("wistron"))
    opts = Opts(image=image, vm_user="example-user", vm_password="example-password")
    assert vm.collect(device, "mount", opts) == ["cp-01: Mounted in VirtualMedia slot 1"]
    assert rf.posts[insert] == {
        "Image": image, "TransferProtocolType": "CIFS",
        "UserName": "example-user", "Password": "example-password",
    }
    with pytest.raises(CapUnsupported, match="expected one inserted"):
        vm.collect(device, "eject", Opts())
    assert vm.collect(device, "eject", opts) == ["cp-01: Ejected VirtualMedia slot 1"]
    assert rf.posts[eject] == {}
    assert rf.data[busy]["Inserted"] is True


def test_wistron_gpu_uses_uuid_when_firmware_repeats_module_serial():
    from nodetools_runtime.subjects import inventory

    root = "/redfish/v1/Systems"
    system = root + "/HGX_Baseboard_0"
    processors = system + "/Processors"
    rf = FakeRedfish({
        root: {"Members": [{"@odata.id": system}]},
        system: {"SerialNumber": "module"},
        processors + "?$expand=.": {"Members": [
            {"@odata.id": processors + "/GPU_0", "Id": "GPU_0", "SerialNumber": "module",
             "Links": {"PCIeDevice": {"@odata.id": "/redfish/v1/Chassis/GPU_0/PCIeDevices/0"}}},
            {"@odata.id": processors + "/GPU_1", "Id": "GPU_1", "SerialNumber": "module",
             "UUID": "gpu1-uuid"},
        ]},
        "/redfish/v1/Chassis/GPU_0/PCIeDevices/0": {"UUID": "gpu0-uuid"},
    })
    device = _device(redfish=rf, odm=oem.get("wistron"))
    assert inventory._gpu_serials(device) == [
        "cp-01: GPU_0 serial=- uuid=gpu0-uuid", "cp-01: GPU_1 serial=- uuid=gpu1-uuid",
    ]


def test_lenovo_host_bmc_and_virtual_media_readback(monkeypatch):
    from types import SimpleNamespace

    from nodetools_runtime.errors import CapUnsupported, TransportError
    from nodetools_runtime.oem.vendors.lenovo.nvl.gb300.compute_tray import LenovoNvl
    from nodetools_runtime.subjects import management

    managers = "/redfish/v1/Managers"
    bmc, hmc = managers + "/BMC_0", managers + "/HGX_BMC_0"
    system = "/redfish/v1/Systems/System_0"
    media = bmc + "/VirtualMedia"
    cd = media + "/CD1"
    toggle = bmc + "/Actions/Oem/AMIVirtualMedia.EnableRMedia"
    insert = cd + "/Actions/VirtualMedia.InsertMedia"
    eject = cd + "/Actions/VirtualMedia.EjectMedia"
    task = "/redfish/v1/TaskService/Tasks/7"
    image = "nfs://images.example.test/iso/probe.iso"
    location = "//images.example.test/iso/probe.iso"
    state = {"RMediaStatus": "Disabled"}
    slot = {"Inserted": False, "Actions": {
        "#VirtualMedia.InsertMedia": {"target": insert},
        "#VirtualMedia.EjectMedia": {"target": eject},
    }}
    collection = {"Members": []}
    rf = FakeRedfish({
        managers: {"Members": [{"@odata.id": bmc}, {"@odata.id": hmc}]},
        bmc: {"ManagerType": "BMC", "FirmwareVersion": "3.04.0",
              "VirtualMedia": {"@odata.id": media}, "Oem": {"Ami": {"VirtualMedia": state}},
              "Actions": {"Oem": {"#AMIVirtualMedia.EnableRMedia": {"target": toggle}}}},
        hmc: {"ManagerType": "BMC", "FirmwareVersion": "HMC"},
        system: {"Links": {"ManagedBy": [{"@odata.id": bmc}]}},
        media: collection, cd: slot,
        task: {"TaskState": "Exception", "Messages": [{"MessageId": "Test.InsertMediaError"}]},
    })
    post = rf.post

    def transition(path, payload, timeout=None):
        post(path, payload, timeout)
        if path == toggle:
            enabling = payload["RMediaState"] == "Enable"
            state["RMediaStatus"] = "Enabled" if enabling else "Disabled"
            collection["Members"] = [{"@odata.id": cd}] if enabling else []
            return 200, {"error": {"code": "Ami.1.0.DelayInActionCompletion"}}
        if path == insert:
            assert payload == {"Image": location, "TransferProtocolType": "NFS"}
            if rf.data[task]["TaskState"] == "Completed":
                slot.update(Inserted=True, Image=location)
            return 202, {"@odata.id": task}
        assert path == eject
        slot.update(Inserted=False, Image=None)
        return 204, None

    monkeypatch.setattr(rf, "post", transition)
    device = _device(redfish=rf, odm=LenovoNvl())
    monkeypatch.setattr(oem, "for_device", lambda _device: device.odm)
    assert management.bmc(device, "info") == ["FirmwareVersion 3.04.0"]

    options = SimpleNamespace(image=image)
    with pytest.raises(TransportError, match="Test.InsertMediaError"):
        vm.collect(device, "mount", options)
    assert not slot["Inserted"]
    rf.data[task]["TaskState"] = "Completed"
    assert "Mounted in VirtualMedia slot CD1" in vm.collect(device, "mount", options)[-1]
    with pytest.raises(CapUnsupported, match="eject inserted media"):
        vm.collect(device, "stop", options)
    assert "Ejected VirtualMedia slot CD1" in vm.collect(device, "eject", options)[0]
    assert "Remote Media disabled" in vm.collect(device, "stop", options)[0]
    assert state["RMediaStatus"] == "Disabled" and not collection["Members"]


def test_lenovo_macs_keeps_empty_and_repeated_addresses_across_pages():
    from nodetools_runtime.oem.vendors.lenovo.nvl.gb300.compute_tray import LenovoNvl
    system = "/redfish/v1/Systems/System_0"
    path = system + "/EthernetInterfaces"
    mac = "02:00:00:00:00:01"
    rf = FakeRedfish({
        system: {"EthernetInterfaces": {"@odata.id": path}},
        path: {"Members": [{"Id": "9", "MACAddress": mac}], "Members@odata.nextLink": path+"?p=2"},
        path+"?p=2": {"Members": [{"Id": "2"}, {"Id": "1", "MACAddress": mac}]},
    })
    rows = macs(_device(redfish=rf, odm=LenovoNvl()), None, None)
    assert [r.split("  ")[0] for r in rows] == ["cp-01: 9,"+mac, "cp-01: 2,NA", "cp-01: 1,"+mac]


@pytest.mark.parametrize("state", ["active", "pending", "stage"])
def test_smc_b300_base_is_idempotent_and_never_resets(state):
    from copy import deepcopy

    system = "/redfish/v1/Systems/1"
    pending = system + "/Bios/SD"
    expected = {"SNC": "Disabled", "IntelVirtualizationTechnology": "Disabled"}
    previous = {"SNC": "Enabled", "IntelVirtualizationTechnology": "Enabled"}

    class ReadbackRedfish(FakeRedfish):
        def __init__(self, data):
            super().__init__(data)
            self.patch_calls = []

        def patch(self, path, body, **kwargs):
            self.patch_calls.append((path, deepcopy(body)))
            result = super().patch(path, body, **kwargs)
            self.data[path] = deepcopy(body)
            return result

    rf = ReadbackRedfish({
        system + "/Bios": {"Attributes": expected if state == "active" else previous},
        pending: {"Attributes": previous if state == "stage" else expected},
    })
    device = _device(redfish=rf)
    device.identity = {"model": "SYS-822GS-NB3RT", "manufacturer": "Supermicro"}
    device.odm = oem.for_device(device)
    first = bios.collect(device, "base", None)
    second = bios.collect(device, "base", None)
    assert first == second
    if state == "active":
        assert "already active" in first[0]
    else:
        assert "Pending BIOS:" in first[0] and "then power-cycle" in first[-1]
    assert rf.patch_calls == ([(pending, {"Attributes": expected})] if state == "stage" else [])
    assert not rf.posts and not device.ipmi.calls


def test_smc_b300_routing_hint_does_not_bypass_base_identity(monkeypatch):
    from nodetools_runtime.oem.vendors.smc.hgx.b300 import SmcB300
    from nodetools_runtime.oem.vendors.smc.hgx.models import SmcRedfish

    device = _device()
    device.vars.update(platform="hgx", oem="smc", gpu="b300")
    device.odm = oem.for_device(device)
    assert isinstance(device.odm, SmcB300)
    calls = []

    def legacy_base(adapter, current, action):
        calls.append((current, action))
        return ["legacy base"]

    monkeypatch.setattr(SmcRedfish, "bios", legacy_base)
    monkeypatch.setattr(SmcB300, "_apply_b300_base",
                        lambda *args: pytest.fail("routing hint bypassed BIOS preset identity"))
    assert device.odm.bios(device, "base") == ["legacy base"]
    assert calls == [(device, "base")]
    assert not device.ipmi.calls
