import json
from threading import Barrier

import pytest

from nodetools_runtime import cli
from nodetools_runtime.audit import redfish_snapshot as snapshots
from nodetools_runtime.core import runtime
from nodetools_runtime.errors import CapUnsupported, NodetoolsError

ROOT = snapshots.ROOT
SYSTEM = ROOT + "/Systems/system"
BIOS = SYSTEM + "/Bios"
SEEDS = {ROOT, ROOT + "/Systems", ROOT + "/Chassis", ROOT + "/Managers"}


def test_parallel_capture_and_offline_replay(tmp_path, monkeypatch, capsys):
    ready = Barrier(4)
    calls = []
    clients = []
    replies = {
        ROOT: (200, {"RedfishVersion": "1.2.3.4",
                     "External": {"@odata.id": "https://other.example/redfish/v1/Systems/extra"}}),
        ROOT + "/Systems": (200, {"Members": [{"@odata.id": "https://192.0.2.20" + SYSTEM}]}),
        SYSTEM: (200, {"Model": "GB300 NVL72", "Manufacturer": "Wistron",
                       "SerialNumber": "unit-private", "Bios": {"@odata.id": BIOS},
                       "Actions": {"Reset": {"target": SYSTEM + "/Actions/Reset"}}}),
        BIOS: (200, {"Attributes": {"Language": "English", "HostName": "private-host"},
                     "Message": "must redact sample-password"}),
        SYSTEM + "/BootOptions": (None, None),
    }

    class BMC:
        def __init__(self):
            clients.append(self)
            self.closed = False

        def set_deadline(self, deadline):
            pass

        def get_raw(self, path, *, follow_redirects):
            assert not follow_redirects
            calls.append(path)
            if path in SEEDS:
                ready.wait(timeout=3)
            return replies.get(path, (404, {"error": {"code": "not_found"}}))

        def close(self):
            self.closed = True

    snapshot = snapshots.capture(
        "192.0.2.20", BMC, {"role": "compute", "platform": "nvl", "oem": "wistron"},
        ("private-host", "192.0.2.20", "sample-password"), workers=4, seconds=8, limit=80,
    )
    assert len(clients) == 4 and all(client.closed for client in clients)
    assert len(calls) == len(set(calls))
    assert SYSTEM + "/Actions/Reset" not in calls
    encoded = json.dumps(snapshot)
    for value in ("unit-private", "private-host", "192.0.2.20", "sample-password", "other.example"):
        assert value not in encoded
    assert "1.2.3.4" in encoded
    assert snapshot["capture"]["transport_errors"] == 1

    path = tmp_path / "capture.json"
    snapshots.save(path, snapshot)
    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(NodetoolsError, match="cannot save"):
        snapshots.save(path, snapshot)

    def no_network(*args, **kwargs):
        raise AssertionError("replay contacted a live device")

    monkeypatch.setattr(runtime, "build_device", no_network)
    assert cli.main(["redfish", "replay", str(path), "nodebios"]) == 0
    assert "snapshot:Language=English" in capsys.readouterr().out
    assert cli.main(["redfish", "replay", str(path), "nodeboot"]) == 1

    replay = snapshots.Replay(snapshots.load(path))
    assert replay.get_raw(ROOT + "/Chassis")[0] == 404
    assert replay.get_raw(SYSTEM + "/BootOptions")[0] is None
    assert replay.get_raw(ROOT + "/Chassis/missing")[0] is None
    assert replay.failed == {SYSTEM + "/BootOptions"}
    assert replay.missing == {ROOT + "/Chassis/missing"}
    with pytest.raises(CapUnsupported, match="read-only"):
        replay.patch(BIOS, {})


def test_request_limit_records_pending_work():
    class BMC:
        def set_deadline(self, deadline):
            pass

        def get_raw(self, path, *, follow_redirects):
            return 200, {"Systems": {"@odata.id": ROOT + "/Systems"}}

        def close(self):
            pass

    result = snapshots.capture("bmc.example", BMC, {}, (), workers=4, seconds=2, limit=1)
    assert list(result["resources"]) == [ROOT]
    assert result["capture"]["pending"] > 0


def test_capture_reports_progress_while_request_is_in_flight(monkeypatch):
    from threading import Event

    release = Event()
    updates = []

    class BMC:
        def set_deadline(self, deadline):
            pass

        def get_raw(self, path, *, follow_redirects):
            release.wait(0.5)
            return 200, {}

        def close(self):
            pass

    def report(elapsed, completed, active, pending):
        updates.append((completed, active, pending))
        if len(updates) == 2:
            release.set()

    monkeypatch.setattr(snapshots, "_PROGRESS_INTERVAL", 0.01)
    result = snapshots.capture("bmc.example", BMC, {}, (), workers=1, seconds=2,
                               limit=1, progress=report)
    assert len(updates) >= 2
    assert updates[0][:2] == updates[1][:2] == (0, 1)
    assert result["capture"]["stop_reason"] == "request limit"


def test_snapshot_keeps_psu_serial_relationships_without_serial_values():
    from nodetools_runtime.audit.redfish_snapshot import Redactor

    scrub = Redactor(("https", "192.0.2.10"), ())
    a = scrub.clean({"SerialNumber": "private-unit-alpha"})["SerialNumber"]
    b = scrub.clean({"SerialNumber": "private-unit-beta"})["SerialNumber"]
    assert a != b
    assert a == scrub.clean({"SerialNumber": "private-unit-alpha"})["SerialNumber"]
    assert scrub.clean({"SerialNumber": "unknown"})["SerialNumber"] == "unknown"
    assert scrub.clean({"SerialNumber": None})["SerialNumber"] is None
    assert "private-unit" not in a + b
    assert scrub.clean({"Password": "keep-private"})["Password"] == "<redacted>"


@pytest.mark.parametrize(
    "variant,error",
    [("complete", None), ("collapsed", "expected 2 readings"),
     ("missing", "no captured response"), ("http-error", "GET /redfish/v1/Chassis/1/Power: 500"),
     ("wrong-path", "expected GETs")],
)
def test_strict_psu_snapshot_verifies_production_reads(tmp_path, monkeypatch, capsys, variant, error):
    import gzip

    def no_network(*args, **kwargs):
        raise AssertionError("strict replay must replace both live transports")

    monkeypatch.setattr(runtime, "Redfish", no_network)
    monkeypatch.setattr(runtime, "Ipmi", no_network)
    power = ROOT + "/Chassis/1/Power"
    scrub = snapshots.Redactor(("https", "192.0.2.10"), ())
    body = scrub.clean({"PowerSupplies": [
        {"MemberId": str(i), "Name": f"PSU {i}", "SerialNumber": f"supply-{i}",
         "Manufacturer": "test-supply", "PowerInputWatts": 200 * i, "Status": {"Health": "OK"}}
        for i in range(2)
    ]})
    if variant == "collapsed":
        for entry in body["PowerSupplies"]:
            entry["SerialNumber"] = "<redacted>"
    resources = {} if variant == "missing" else {
        power: {"status": 500 if variant == "http-error" else 200, "body": body},
    }
    archive = tmp_path / "capture.json.gz"
    with gzip.open(archive, "wt", encoding="utf-8") as stream:
        json.dump({"schema": 1, "device": {"platform": "hgx", "oem": "aivres",
                                         "generation": "b300", "role": "compute"},
                   "resources": resources}, stream)
    expected = power + "?$expand=." if variant == "wrong-path" else power
    rc = cli.main(["redfish", "replay", str(archive), "nodepsu", "--details",
                   "--expect-rows", "2", "--expect-path", expected])
    output = capsys.readouterr()
    if error:
        assert rc == 1 and error in output.err
    else:
        assert rc == 0
        assert "snapshot verified: 2 readings, 1 GETs" in output.err
        assert sum(line.startswith("snapshot:") for line in output.out.splitlines()) == 2


def test_mac_redaction_keeps_invalid_placeholders_invalid():
    from nodetools_runtime.subjects.boot_nics import mac

    scrub = snapshots.Redactor(("https", "192.0.2.10"), ())
    values = ["00:00:00:00:00:00", "FFFFFFFFFFFF", "0011AA22BB33", "00-11-AA-22-BB-33"]
    actual = scrub.clean({"AssociatedNetworkAddresses": values})["AssociatedNetworkAddresses"]
    assert [mac(x) for x in actual[:2]] == [None, None]
    assert mac(actual[2]) == mac(actual[3])
    assert mac(actual[2]) != mac(values[2])


def test_explicit_bios_registry_paths_and_local_location_are_captured():
    descriptor = ROOT + "/Registries/BiosAttributeRegistry"
    payload = "/registries/BiosAttributeRegistry.1.0.0.json"
    calls = []
    class BMC:
        def set_deadline(self, deadline):
            pass
        def close(self):
            pass
        def get_raw(self, path, **kwargs):
            calls.append(path)
            if path == ROOT:
                return 200, {}
            if path == descriptor:
                return 200, {"Location": [{"Language": "en", "Uri": payload}]}
            if path == payload:
                return 200, {"RegistryEntries": {"Attributes": [
                    {"AttributeName": "SNC", "Type": "Enumeration"}]}}
            return 404, {}
    data = snapshots.capture("bmc.example", BMC, {}, (), workers=2,
                             seconds=5, limit=40, extra_paths=[descriptor])
    assert data["resources"][payload]["status"] == 200
    assert descriptor in calls and payload in calls
    for path in ("/registries/../etc/passwd", "/registries/%2e%2e/secrets",
                 "https://other.example/registries/file.json"):
        assert snapshots.resource_path(path) is None


def test_smc_pxe_mac_forms_share_one_replacement():
    from nodetools_runtime.audit.redfish_snapshot import Redactor

    mask = Redactor("example.invalid", [])
    item = mask.clean({
        "DisplayName": "UEFI PXE IPv4 Adapter - AA:BB:CC:DD:EE:FF - AABBCCDDEEFF",
        "UefiDevicePath": "PciRoot(0x16)/MAC(AABBCCDDEEFF,0x1)",
        "MACAddress": "AA:BB:CC:DD:EE:FF",
    })
    mac = item["MACAddress"]
    raw = mac.replace(":", "")
    assert raw.startswith("02")
    assert item["DisplayName"].endswith(f"{mac} - {raw}")
    assert item["UefiDevicePath"] == f"PciRoot(0x16)/MAC({raw},0x1)"

def test_bios_and_fixed_order_mac_labels_share_redaction_mapping():
    scrub = snapshots.Redactor(("https", "192.0.2.10"), ())
    cleaned = scrub.clean({
        "MACAddress": "AA:BB:CC:DD:EE:FF",
        "UefiDevicePath": "PciRoot(0x16)/MAC(AABBCCDDEEFF,0x1)",
        "UEFINetwork": ["PXE IPv4 Adapter (MAC:AABBCCDDEEFF)"],
        "DisplayName": "UEFI PXE IPv4 Adapter (MAC:AABBCCDDEEFF)",
        "Description": "UEFI PXE AABBCCDDEEFF",
        "Attributes": {"UEFINETWORKBootOption_1": "UEFI PXE (MAC:AABBCCDDEEFF)"},
        "FirmwareVersion": "01.07.07.00",
    })
    address = cleaned["MACAddress"].replace(":", "")
    assert address != "aabbccddeeff"
    assert address in cleaned["UefiDevicePath"]
    assert address in cleaned["UEFINetwork"][0]
    assert address in cleaned["DisplayName"]
    assert address in cleaned["Description"]
    assert address in cleaned["Attributes"]["UEFINETWORKBootOption_1"]
    assert "aabbccddeeff" not in json.dumps(cleaned).lower()
    assert cleaned["FirmwareVersion"] == "01.07.07.00"


@pytest.fixture
def dump_fixture(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace

    inv = tmp_path / "inventory.ini"
    inv.write_text("[compute]\nn1 host=192.0.2.1 platform=hgx oem=smc "
                   "bmc_username=user bmc_password=test ipmi_bmc_username=user ipmi_bmc_password=test\n")
    output = tmp_path / "capture.json"

    def run(paths, replies, limit=100):
        calls = []

        class Client:
            def set_deadline(self, deadline):
                pass

            def get_raw(self, path, **kwargs):
                calls.append(path)
                if path == ROOT:
                    return 200, {"RedfishVersion": "1.15.0"}
                return replies.get(path, (404, {"error": {"code": "missing"}}))

            def close(self):
                pass

        monkeypatch.setattr(runtime, "build_device", lambda *a, **kw: SimpleNamespace(redfish=Client()))
        args = ["redfish", "dump", "n1", "-i", str(inv), "-o", str(output),
                "--workers", "1", "--max-requests", str(limit)]
        for path in paths:
            args.extend(["--path", path])
        rc = cli.main(args)
        return rc, snapshots.load(output), capsys.readouterr(), calls

    return run


@pytest.mark.parametrize("status,body,reason", [
    (404, {"error": {"code": "missing"}}, "HTTP 404"),
    (403, {}, "HTTP 403"),
    (503, {}, "HTTP 503"),
    (None, None, "transport error"),
    (200, {"error": {"code": "failed"}}, "Redfish error"),
    (200, None, "invalid JSON"),
    (200, {"Members": [], "Members@odata.count": 1}, "incomplete collection"),
])
def test_required_dump_preserves_failed_and_successful_reads(dump_fixture, status, body, reason):
    rc, data, out, calls = dump_fixture([BIOS, SYSTEM, BIOS + "/"], {
        BIOS: (status, body), SYSTEM: (200, {"Id": "1"})})
    assert rc == 1 and "Partial snapshot" in out.out
    assert BIOS in out.err and reason in out.err
    assert data["capture"]["complete"] is False
    assert data["capture"]["required_paths"] == [BIOS, SYSTEM]
    assert list(data["capture"]["required_failures"]) == [BIOS]
    assert data["resources"][BIOS]["status"] == status
    assert data["resources"][SYSTEM]["body"]["Id"] == "1"
    assert calls.count(BIOS) == 1


def test_dump_lists_each_unreached_required_path(dump_fixture):
    rc, data, out, calls = dump_fixture([BIOS, SYSTEM], {}, limit=1)
    assert rc == 1 and calls == [ROOT]
    assert data["capture"]["stop_reason"] == "request limit"
    assert set(data["capture"]["required_failures"]) == {SYSTEM, BIOS}
    assert all(path in out.err for path in (BIOS, SYSTEM))
    assert "request limit" in out.err


@pytest.mark.parametrize("second_status", [200, 404])
def test_required_collection_pages_and_optional_misses(dump_fixture, second_status):
    base = SYSTEM + "/BootOptions"
    first, second = base + "?$top=1", base + "?cursor=2"
    rc, data, out, calls = dump_fixture([first], {
        first: (200, {"Members": [{"Id": "A"}], "Members@odata.count": 2,
                      "@odata.nextLink": "?cursor=2"}),
        second: (second_status, {"Members": [{"Id": "B"}]})})
    assert calls.count(second) == 1
    assert data["resources"][ROOT + "/Managers"]["status"] == 404
    if second_status == 200:
        assert rc == 0 and data["capture"]["complete"]
        assert not data["capture"]["required_failures"]
    else:
        assert rc == 1 and not data["capture"]["complete"]
        assert first in out.err and second in out.err and "HTTP 404" in out.err


def test_unrelated_partial_capture_does_not_fail_required_read(dump_fixture):
    rc, data, out, calls = dump_fixture([BIOS], {BIOS: (200, {"Attributes": {}})}, limit=2)
    assert calls == [ROOT, BIOS] and rc == 0
    assert not data["capture"]["complete"] and "Partial snapshot" in out.out
    assert not data["capture"]["required_failures"]


def test_dump_time_budget_reports_unreached_path(dump_fixture, monkeypatch):
    from types import SimpleNamespace
    from itertools import chain, repeat

    clock = chain([0, 0, 0], repeat(100))
    monkeypatch.setattr(snapshots, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    rc, data, out, calls = dump_fixture([BIOS], {})
    assert calls == [ROOT] and rc == 1
    assert data["capture"]["stop_reason"] == "time budget"
    assert BIOS in out.err and "time budget" in out.err


def test_required_empty_collection_is_valid(dump_fixture):
    rc, data, out, calls = dump_fixture([SYSTEM + "/BootOptions"], {
        SYSTEM + "/BootOptions": (200, {"Members": [], "Members@odata.count": 0})})
    assert rc == 0 and data["capture"]["complete"]


def test_default_dump_keeps_optional_responses(dump_fixture):
    rc, data, out, calls = dump_fixture([], {})
    assert rc == 0 and data["capture"]["complete"]
    assert "required_failures" not in data["capture"]
    assert data["resources"][ROOT + "/Systems"]["status"] == 404
