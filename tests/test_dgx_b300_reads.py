"""DGXB300 model-specific firmware and GPU reads."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nodetools_runtime.errors import TransportError
from nodetools_runtime.oem.vendors.nvidia.hgx.dgx_b300 import DgxB300

FW = "/redfish/v1/UpdateService/FirmwareInventory"
SYSTEM = "/redfish/v1/Systems/DGX"


def sample():
    rows = [dict(Name=name, Version="1", DataSourceUri=FW + "/" + name)
            for name in ("HostBIOS_0", "HGX_FW_BMC_0")]
    page = {"Members": [{"@odata.id": r["DataSourceUri"]} for r in reversed(rows)],
            "Members@odata.count": 2, "Oem": {"Ami": {"FirmwareInventory": rows}}}
    data = {FW: page, SYSTEM: dict(Model="DGXB300", Manufacturer="NVIDIA",
                                  PowerState="Off", BiosVersion="01.00.08"),
            "/redfish/v1/Managers/BMC": dict(Id="BMC", FirmwareVersion="01.01.44")}
    rf = SimpleNamespace(timeout=8, get=Mock(side_effect=lambda path, **kw: data[path]))
    return SimpleNamespace(vars={}, redfish=rf, name="test"), page, rows


def test_offline_hgx_uses_inventory_and_preserves_both_orders():
    dev, _, _ = sample()
    adapter = DgxB300()
    assert adapter.monitor_gpu_sensor(dev) == {}
    assert adapter.firmware_summary(dev)[2:] == [
        "HGX_FW_BMC_0 BMC   1", "HGX_FW_BMC_0  1", "HostBIOS_0  1"]
    dev.redfish.get.assert_called_with(FW, timeout=20)
    dev.options = SimpleNamespace(timeout_explicit=True)
    assert adapter.firmware_inventory(dev) == ["test: HostBIOS_0,1", "test: HGX_FW_BMC_0,1"]
    dev.redfish.get.assert_called_with(FW)


@pytest.mark.parametrize("case", ["count", "duplicate", "missing", "next", "version", "uri"])
def test_reject_partial_firmware(case):
    dev, page, rows = sample()
    if case == "count":
        page["Members@odata.count"] = 3
    elif case == "duplicate":
        rows[1] = rows[0]
    elif case == "missing":
        rows.pop()
    elif case == "next":
        page["Members@odata.nextLink"] = FW + "?$skip=2"
    elif case == "version":
        rows[0]["Version"] = ""
    else:
        rows[0]["DataSourceUri"] = FW + "/unknown"
    with pytest.raises(TransportError):
        DgxB300().firmware_inventory(dev)
