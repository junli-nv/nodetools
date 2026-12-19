"""Offline checks for collection completeness and private site artifacts."""
from pathlib import Path
from types import SimpleNamespace
import subprocess
import pytest
from nodetools_runtime.caps import common as caps
from nodetools_runtime.subjects import common
from nodetools_runtime.errors import TransportError

BASE = "/redfish/v1/Chassis/1/Sensors"


@pytest.mark.parametrize("mode", ["entries", "expanded", "fallback"])
@pytest.mark.parametrize("fault", [None, "loop", "external", "missing", "count", "repeat", "changed"])
def test_paged_collection(mode, fault):
    first = BASE + "?$expand=." if mode == "expanded" else BASE
    second = BASE + "?cursor=2"
    rows = [{"@odata.id": BASE + "/" + i, "Id": i, "Reading": 0} for i in ("9", "1")]
    a = {"Members": rows[:1], "Members@odata.nextLink": "?cursor=2", "Members@odata.count": 2}
    b = {"Members": rows[1:]}
    pages = {first: a, second: b}
    if fault == "loop":
        b["Members@odata.nextLink"] = second
    if fault == "external":
        a["Members@odata.nextLink"] = "https://example.invalid/next"
    if fault == "missing":
        del pages[second]
    if fault == "count":
        a["Members@odata.count"] = 3
    if fault == "repeat":
        b["Members"] = rows[:1]
    if fault == "changed":
        b["Members@odata.count"] = 3
    calls = []

    def get(uri):
        calls.append(uri)
        return pages.get(uri)

    rf = SimpleNamespace(get=get)

    def read():
        if mode == "entries":
            return common.entries(SimpleNamespace(redfish=rf), BASE)
        return caps.enumerate_sensors(rf, "1")

    if fault:
        with pytest.raises(TransportError):
            read()
        assert all(x.startswith(BASE) for x in calls)
    else:
        assert read() == rows
        assert calls == ([BASE + "?$expand=."] if mode == "fallback" else []) + [first, second]


def test_private_files_stay_out_of_git():
    root = Path(__file__).resolve().parents[1]
    if not (root / ".git").exists():
        pytest.skip("source distribution without Git index")
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
    private = {"inventory.ini", "inventory.generated.ini", "hosts.list", "hosts.bcm.list",
               "passwd.sh", ".t1", ".env"}
    assert not [f for f in tracked if f.startswith(("logs/", ".health-run.")) or
                Path(f).name in private or f.endswith(".log")]
    paths = ["logs/a.json", ".health-run.current", ".health-run.example/report.json", "inventory.ini"]
    ignored = subprocess.check_output(["git", "check-ignore", "--no-index", *paths], cwd=root)
    assert ignored.decode().splitlines() == paths


def test_missing_detail_after_first_page_is_not_partial_success():
    pages = {
        BASE: {"Members": [{"Id": "A", "Reading": 3}], "Members@odata.nextLink": BASE + "?p=2"},
        BASE + "?p=2": {"Members": [{"@odata.id": BASE + "/B"}]},
    }
    rf = SimpleNamespace(get=pages.get)
    with pytest.raises(TransportError):
        common.entries(SimpleNamespace(redfish=rf), BASE)
    with pytest.raises(TransportError):
        caps.enumerate_collection(rf, BASE)


@pytest.mark.parametrize("key", ["Members@odata.nextLink", "@odata.nextLink"])
@pytest.mark.parametrize("relative", [True, False])
def test_same_cursors_across_readers(key, relative):
    from nodetools_runtime.subjects import firmware, boot_nics
    a, b = [{"@odata.id": BASE + "/" + i, "Id": i} for i in "21"]
    pages = {BASE: {"Members": [a], key: ("" if relative else BASE) + "?cursor=x"},
             BASE + "?cursor=x": {"Members": [b]}, BASE + "/2": a, BASE + "/1": b}
    device = SimpleNamespace(redfish=SimpleNamespace(get=pages.get))
    assert common.entries(device, BASE) == [a, b]
    for read in (firmware.collection, boot_nics.members):
        assert [row for _, row in read(device, BASE, required=True)] == [a, b]
