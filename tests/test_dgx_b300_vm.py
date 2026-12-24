"""DGXB300 virtual CD checks through the shared virtual media dispatcher."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from nodetools_runtime.errors import CapUnsupported, NodetoolsError, TransportError
from nodetools_runtime.oem.vendors.nvidia.hgx import dgx_b300_vm as media
from nodetools_runtime.oem.vendors.nvidia.hgx.dgx_b300 import DgxB300
from nodetools_runtime.subjects import vm

URL = "nfs://192.0.2.5/iso/probe.iso"
CD = media.MEDIA + "/CD1"
TASK = "/redfish/v1/TaskService/Tasks/9"


class Wire:
    def __init__(self):
        self.enabled = False
        self.posts = []
        self.firmware = "01.01.44"
        self.phase = "Completed"
        self.polls = 0
        self.delay = media.DELAY
        self.slots = {}
        for i in range(1, 5):
            path = media.MEDIA + "/CD" + str(i)
            actions = {"#VirtualMedia." + name: {
                "target": path + "/Actions/VirtualMedia." + name,
                "@Redfish.ActionInfo": path + "/" + name + "ActionInfo"}
                for name in ("InsertMedia", "EjectMedia")}
            self.slots[path] = {"@odata.id": path, "Id": "CD" + str(i), "MediaTypes": ["CD"],
                                "Actions": actions, "Inserted": False, "Image": None}

    def get(self, path):
        if path == media.MANAGER:
            config = {"CDInstances": 4, "RMediaStatus": "Enabled" if self.enabled else "Disabled"}
            return {"FirmwareVersion": self.firmware, "Oem": {"Ami": {"VirtualMedia": config}},
                    "Actions": {"Oem": {"#AMIVirtualMedia.EnableRMedia": {"target": media.TOGGLE}}}}
        if path == "/redfish/v1/Systems/DGX":
            return {"Manufacturer": "NVIDIA", "Model": "DGXB300"}
        if path == media.MEDIA:
            rows = [{"@odata.id": p} for p in self.slots] if self.enabled else []
            return {"Members": rows, "Members@odata.count": len(rows)}
        if path == TASK:
            self.polls += 1
            return {"TaskState": self.phase if self.polls >= 10 else "Running"}
        if path.endswith("/InsertMediaActionInfo"):
            return {"Parameters": [{"Name": "TransferProtocolType", "AllowableValues": ["NFS"]}]}
        return deepcopy(self.slots[path])

    def post(self, path, body):
        self.posts.append((path, body))
        if path == media.TOGGLE:
            self.enabled = body["RMediaState"] == "Enable"
            return 200, {"error": {"code": self.delay, "@Message.ExtendedInfo": [
                {"Severity": "OK", "MessageId": self.delay}]}}
        if path == CD + "/Actions/VirtualMedia.InsertMedia":
            assert body == dict(Image=URL, WriteProtected=True, TransferProtocolType="NFS",
                                TransferMethod="Stream", Inserted=True)
            self.slots[CD].update(body, Image="//192.0.2.5:0/iso/probe.iso", ConnectedVia="URI")
            return 202, {"@odata.id": TASK}
        assert path == CD + "/Actions/VirtualMedia.EjectMedia" and body == {}
        self.slots[CD].update(Inserted=False, Image=None)
        return 204, None


@pytest.fixture
def device(monkeypatch):
    monkeypatch.setattr(media.time, "sleep", lambda _: None)
    return SimpleNamespace(name="dgx", vars={}, redfish=Wire(), odm=DgxB300())


def call(device, action, image=URL):
    return vm.collect(device, action, SimpleNamespace(image=image))


def test_lifecycle(device):
    assert "slots=0" in call(device, "status")[0]
    assert call(device, "mount") == ["CD1\tinserted=True\timage=" + URL]
    assert device.redfish.polls == 10
    assert len(call(device, "status")) == 5
    for action, url in [("mount", URL), ("stop", URL), ("eject", URL.replace("iso/", "other/"))]:
        with pytest.raises(CapUnsupported):
            call(device, action, url)
    assert len(device.redfish.posts) == 2
    assert "inserted=False" in call(device, "umount")[0]
    assert "Disabled" in call(device, "stop")[0]
    assert len(device.redfish.posts) == 4


@pytest.mark.parametrize("url", ["smb://host/a.iso", "http://host/a.iso", "nfs://host/a.txt",
                                 "nfs://user@host/a.iso", "nfs://host:2049/a.iso"])
def test_invalid_source_before_enable(device, url):
    with pytest.raises(NodetoolsError):
        call(device, "mount", url)
    assert not device.redfish.posts


def test_guard_firmware_and_action(device):
    device.redfish.firmware = "other"
    with pytest.raises(CapUnsupported):
        call(device, "enable")
    assert not device.redfish.posts
    device.redfish.firmware = "01.01.44"
    device.redfish.enabled = True
    device.redfish.slots[CD]["Actions"].clear()
    with pytest.raises(CapUnsupported):
        call(device, "mount")
    assert not device.redfish.posts


@pytest.mark.parametrize("phase", ["Exception", "Running"])
def test_task_failure_never_reposts(device, phase):
    device.redfish.phase = phase
    with pytest.raises(TransportError, match="task"):
        call(device, "insert")
    assert len(device.redfish.posts) == 2


def test_unknown_ami_error_blocks_insert(device):
    device.redfish.delay = "Ami.1.0.Other"
    with pytest.raises(TransportError, match="rejected"):
        call(device, "mount")
    assert len(device.redfish.posts) == 1


def test_only_nfs_zero_port_alias(device):
    assert media._url({"Image": "//192.0.2.5:0/iso/probe.iso", "TransferProtocolType": "CIFS"}) != URL
    assert media._url({"Image": "//192.0.2.5:1/iso/probe.iso", "TransferProtocolType": "NFS"}) != URL


def test_url_free_media_actions(device):
    call(device, "mount")
    with pytest.raises(CapUnsupported):
        call(device, "stop", None)
    assert "inserted=False" in call(device, "eject", None)[0]
    call(device, "eject", None)
    assert "Disabled" in call(device, "stop", None)[0]
    assert len(device.redfish.posts) == 4
