"""The unified evidence index must discover every capture and preserve its payload."""
import hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_all_indexes_and_immutable_payloads_are_reachable():
    base=ROOT/"docs/hardware"
    index=json.loads((base/"MANIFEST.json").read_text())
    assert index["schema"]==3
    discovered={p.relative_to(base).as_posix() for p in base.rglob("MANIFEST.json") if p.parent.name=="redfish-archives"}
    assert discovered=={r["index"] for r in index["archives"]} and discovered
    payloads=index["payload_sha256"]
    frozen=json.loads((ROOT/"tests/fixtures/preserved_evidence_hashes.json").read_text())
    assert len(frozen)==16
    current={Path(name).name:digest for name,digest in payloads.items()}
    for manifest in base.rglob("redfish-archives/manifests/*/*.json"):
        layouts = set()
        for sample in json.loads(manifest.read_text())["samples"]:
            layout = (sample["bmc_version"], sample.get("layout"), sample.get("state"))
            assert layout not in layouts, (manifest, layout)
            layouts.add(layout)
            prior = sample.get("previous_capture")
            while prior:
                assert re.fullmatch(r"[0-9a-f]{40}", prior["commit"])
                assert prior["file"] not in current
                assert re.fullmatch(r"[0-9a-f]{64}", prior["sha256"])
                current[prior["file"]] = prior["sha256"]
                prior = prior.get("previous_capture")
    assert frozen.items() <= current.items()
    assert {p.relative_to(base).as_posix() for p in base.rglob("*.gz")}<set(payloads)
    for path,digest in payloads.items():
        assert hashlib.sha256((base/path).read_bytes()).hexdigest()==digest
    assert not (ROOT/"docs/redfish-archives").exists()
    assert not (ROOT/"docs/bios-profiles").exists()

def test_document_links_and_standard_versions_are_current():
    for path in [ROOT/"README.md",ROOT/"README.en.md",*(ROOT/"docs").rglob("*.md")]:
        text=path.read_text()
        for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)",text):
            target=target.split("#")[0].strip("<>")
            if not target or "://" in target or target.startswith("mailto:") or any(c in target for c in "<>{}"):
                continue
            assert (path.parent/target).resolve().exists(),(path,target)
    cn=(ROOT/"docs/BMC-ADAPTATION-STANDARD.md").read_text()
    en=(ROOT/"docs/BMC-ADAPTATION-STANDARD.en.md").read_text()
    version = re.search(r"版本：([0-9.]+)。", cn).group(1)
    assert "Version: " + version + "." in en
    assert '<a id="CAP-CONSOLE">' in cn
    assert '<a id="TEST-01">' in cn
    for suffix in (".md", ".en.md"):
        for name in ("NEW-MODEL-CHECKLIST", "templates/new-model-onboarding"):
            text = (ROOT / "docs" / (name + suffix)).read_text()
            assert "v" + version in text and "BMC-ADAPTATION-STANDARD" + suffix + "#TEST-01" in text
    assert re.findall(r'<a id="([^"]+)">',cn)==re.findall(r'<a id="([^"]+)">',en)


def test_xe9780_documented_inventory_routes_to_dell():
    from nodetools_runtime.core import model
    from nodetools_runtime import oem
    from nodetools_runtime.core.inventory import CREDENTIALS, Inventory
    from nodetools_runtime.oem.vendors.dell.hgx.models.xe9780 import XE9780

    doc = (ROOT / "docs/DELL-XE9780.md").read_text()
    snippet, = re.findall(r"```ini\n(\[xe9780:vars\].*?)```", doc, re.S)
    defaults = "".join(f"{key}=fixture\n" for key in CREDENTIALS)
    inv = Inventory.from_text("[all:vars]\n" + defaults + "[xe9780]\nfixture host=192.0.2.1\n" + snippet)
    assert isinstance(oem.for_device(model.Device(inv.get("fixture"))), XE9780)


def test_agent_references_current_standard():
    standard = (ROOT / "docs/BMC-ADAPTATION-STANDARD.md").read_text()
    version = re.search(r"版本：([0-9.]+)。", standard).group(1)
    for name in ("AGENTS.md", "AGENTS.en.md"):
        agent = (ROOT / name).read_text(encoding="utf-8")
        assert "canonical v" + version in agent
        assert "[standard v" + version + "]" in agent


def test_bilingual_agent_review_structure():
    def outline(name, other):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "](" + other + ")" in text
        assert re.findall(r"^## (\d+)\.", text, re.M) == list("12345678")
        for target in re.findall(r"\]\(([^)]+)\)", text):
            path, _, anchor = target.partition("#")
            assert (ROOT / path).is_file(), target
            if anchor:
                assert f'id="{anchor}"' in (ROOT / path).read_text(encoding="utf-8")
        markers = r"^(?:## \d+\.|### |[0-9]+\. |- |\| )"
        tokens = r"tests/test_\w+\.py|--[a-z-]+|[A-Z]+-\d+|CAP-[A-Z]+|OPT_[A-Z]+|ae00fcb"
        return [(m[0], sorted(re.findall(tokens, line)),
                 re.findall(r"docs/templates/([\w-]+)", line))
                for line in text.splitlines() if (m := re.match(markers, line))]

    assert outline("AGENTS.md", "AGENTS.en.md") == outline("AGENTS.en.md", "AGENTS.md")


def test_documented_support_table_matches_offline_cli(monkeypatch, capsys):
    from nodetools_runtime import cli
    from nodetools_runtime.core import runtime
    def forbidden(*args, **kwargs):
        raise AssertionError("support catalog must not construct a live device")
    monkeypatch.setattr(runtime, "build_device", forbidden)
    assert cli.main(["inventory", "platforms", "--json"]) == 0
    records = json.loads(capsys.readouterr().out)
    doc = (ROOT / "docs/SUPPORTED_PLATFORMS.md").read_text()
    section = doc.split("<!-- Generated from:", 1)[1].split("## HPE", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("| ")][2:]
    actual = [[item.strip() for item in line.strip("|").split("|")] for line in rows]
    expected = [[record[k] for k in ("platform", "oem", "role", "generation", "model")]
                + [record.get("firmware") or "-", record["status"],
                   ",".join(record["verified_capabilities"])] for record in records]
    assert actual == expected
