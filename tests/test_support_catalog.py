import json
from pathlib import Path

from nodetools_runtime import cli, support
from nodetools_runtime.inventory import Inventory

ROOT = Path(__file__).resolve().parents[1]


def test_hpe_catalog_and_example_do_not_need_inventory_or_network(monkeypatch, capsys):
    def forbidden(*a, **k):
        raise AssertionError("support listing must not load site inventory")
    monkeypatch.setattr(Inventory, "from_file", forbidden)
    assert cli.main(["inventory","platforms","--platform","generic","--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    verified = [r for r in rows if r["status"] == "hardware_verified"]
    assert len(verified) == 2
    assert any(r["model"] == "ProLiant DL380 Gen11" and r["generation"] == "gen11"
               and {"fan","psu","macs","vm","bootorder"} <= set(r["verified_capabilities"])
               for r in verified)
    assert verified[0]["generation"] == "gen10plus" and verified[0]["oem"] == "hpe"
    assert {"fan","psu","temp","inlet","power","macs"} <= set(verified[0]["verified_capabilities"])
    assert cli.main(["inventory","platforms","--platform","generic","--examples"]) == 0
    text = capsys.readouterr().out
    inv = Inventory.from_text(text)
    host = next(iter(inv.hosts.values()))
    assert host.get("platform") == "generic"
    assert host.get("system_model") == "ProLiant DL325 Gen10 Plus"


def test_packaged_validation_catalog_matches_certificates():
    fields = ("configuration","model","bmc_firmware","capability")
    source = json.loads((ROOT/"docs/certified-reads.json").read_text())["records"]
    expected = [{k:r[k] for k in fields} for r in source if r["status"] == "verified"]
    assert json.loads((ROOT/"nodetools_runtime/support-evidence.json").read_text()) == expected
    assert {r["platform"] for r in support.records()} == {"generic","hgx","nvl"}
