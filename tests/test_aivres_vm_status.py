"""Read available media slots without treating a failed OEM service as ready."""
import pytest
from inventory_fixtures import DEFAULTS
from nodetools_runtime import cli, oem
from nodetools_runtime.core import runtime
from nodetools_runtime.errors import AuthError, CapUnsupported, TransportError
from nodetools_runtime.subjects import vm
from test_subjects import FakeRedfish, Opts, _device
from nodetools_runtime.oem.vendors.aivres.hgx.models import AivresRedfish
from nodetools_runtime.oem.vendors.kaytus.hgx.kr9288_x3 import KaytusKr9288

def adapter(vendor):
    return KaytusKr9288() if vendor == "kaytus" else AivresRedfish()

MANAGER = "/redfish/v1/Managers/1"
SERVICE = MANAGER + "/VMMService"
MEDIA = MANAGER + "/VirtualMedia"

def data():
    return {
        MANAGER: {"Id": "1"},
        MEDIA: {"Members@odata.count": 2, "Members": [
            {"@odata.id": MEDIA + "/CD"}, {"@odata.id": MEDIA + "/Floppy"}]},
        MEDIA + "/CD": {"@odata.id": MEDIA + "CD", "Id": "CD", "Inserted": False, "Image": ""},
        MEDIA + "/Floppy": {"@odata.id": MEDIA + "Floppy", "Id": "Floppy", "Inserted": True, "Image": "existing.img"},
    }

@pytest.mark.parametrize("vendor", ["aivres", "kaytus"])
def test_cli_standard_slots_survive_unavailable_oem_service(vendor, tmp_path, monkeypatch, capsys):
    rf = FakeRedfish(data())
    rf.transport_errors = 1
    inv = tmp_path / "inventory.ini"
    inv.write_text("[compute]\nnode host=192.0.2.1 oem=" + vendor +
                   " platform=hgx gpu=b300\n" + DEFAULTS)
    build = runtime.build_device
    def device(host, options, *args, **kwargs):
        return build(host, options, apply_deadline=False, load_profile=False,
                     redfish_factory=lambda *a, **kw: rf,
                     ipmi_factory=lambda *a, **kw: None)
    monkeypatch.setattr(runtime, "build_device", device)
    assert cli.main(["nodevm", "node", "-i", str(inv)]) == 0
    output = capsys.readouterr()
    assert not output.err
    assert "OEM remote mount service unavailable" in output.out
    assert "CD" in output.out and "inserted=False" in output.out
    assert "Floppy" in output.out and "inserted=True" in output.out
    assert not rf.posts and not rf.patches

@pytest.mark.parametrize("vendor", ["aivres", "kaytus"])
def test_status_fallback_does_not_bypass_mount_preparation(vendor):
    rf = FakeRedfish(data())
    device = _device(redfish=rf, odm=adapter(vendor))
    with pytest.raises(TransportError):
        vm.collect(device, "mount", Opts(image="nfs://images.example.test/iso/test.iso"))
    assert not rf.posts and not rf.patches

def test_authentication_failure_does_not_fall_back():
    rf = FakeRedfish(data())
    calls = []
    def get(path, **kwargs):
        calls.append(path)
        raise AuthError("unauthorized")
    rf.get = get
    with pytest.raises(AuthError):
        vm.collect(_device(redfish=rf, odm=adapter("kaytus")), "status", Opts())
    assert calls == [SERVICE]

@pytest.mark.parametrize("failure", ["partial", "duplicate"])
def test_incomplete_standard_media_is_not_success(failure):
    records = data()
    if failure == "partial":
        records[MEDIA]["Members"].pop()
    else:
        records[MEDIA]["Members"][1] = records[MEDIA]["Members"][0]
    rf = FakeRedfish(records)
    with pytest.raises(CapUnsupported, match="VirtualMedia"):
        vm.collect(_device(redfish=rf, odm=adapter("kaytus")), "status", Opts())
    assert not rf.posts and not rf.patches


def test_unknown_inserted_state_remains_explicitly_unknown():
    records = data()
    records[MEDIA + "/CD"]["Inserted"] = None
    lines = vm.collect(_device(redfish=FakeRedfish(records), odm=adapter("kaytus")), "status", Opts())
    assert any("CD" in line and "inserted=NA" in line for line in lines)
    assert any("OEM remote mount service unavailable" in line for line in lines)


def test_other_slot_identity_mismatch_is_rejected():
    records = data()
    records[MEDIA + "/CD"]["@odata.id"] = MEDIA + "/USBStick"
    with pytest.raises(CapUnsupported, match="identity mismatch"):
        vm.collect(_device(redfish=FakeRedfish(records), odm=adapter("kaytus")), "status", Opts())
