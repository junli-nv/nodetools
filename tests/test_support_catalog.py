import json
from pathlib import Path

from nodetools_runtime import cli, support
from nodetools_runtime.core.inventory import Inventory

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
    assert not host.get("system_model")


def test_packaged_validation_catalog_matches_certificates():
    fields = ("configuration","model","bmc_firmware","capability")
    source = json.loads((ROOT/"docs/certified-reads.json").read_text())["records"]
    expected = [{k:r[k] for k in fields} for r in source if r["status"] == "verified"]
    assert json.loads((ROOT/"nodetools_runtime/support/support-evidence.json").read_text()) == expected
    assert {r["platform"] for r in support.records()} == {"generic","hgx","nvl"}


def test_published_table_tracks_runtime_catalog():
    text = (ROOT / "docs/SUPPORTED_PLATFORMS.md").read_text()
    table = text.split("<!-- Generated from: ./nodetools inventory platforms --json -->", 1)[1]
    actual = [[cell.strip() for cell in line.strip("|").split("|")]
              for line in table.strip().split("\n\n", 1)[0].splitlines()[2:]]
    assert actual == [[r["platform"], r["oem"], r["role"], r["generation"], r["model"],
                       r["firmware"] or "-", r["status"], ",".join(r["verified_capabilities"])]
                      for r in support.records()]


def test_nvl_examples_use_system_owners(capsys):
    from nodetools_runtime.core import model
    from nodetools_runtime import oem
    from nodetools_runtime.oem.catalog import COMPONENT_SUPPLIERS

    assert cli.main(["inventory", "platforms", "--platform", "nvl", "--examples"]) == 0
    inv = Inventory.from_text(capsys.readouterr().out)
    for host in inv.hosts.values():
        assert host.get("oem") not in COMPONENT_SUPPLIERS
        assert oem.for_device(model.Device(host)) is not None
    for vendor in ("smc", "lenovo", "wistron"):
        assert {h.role for h in inv.hosts.values() if h.get("oem") == vendor
                and h.get("platform") == "nvl" and h.get("gpu") == "gb300"} == {"compute", "nvswitch", "powershelf"}
