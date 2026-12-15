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
            if prior:
                assert re.fullmatch(r"[0-9a-f]{40}", prior["commit"])
                assert prior["file"] not in current
                current[prior["file"]] = prior["sha256"]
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
    assert "版本：1.5。" in cn and "Version: 1.5." in en
    assert '<a id="CAP-CONSOLE">' in cn
    assert re.findall(r'<a id="([^"]+)">',cn)==re.findall(r'<a id="([^"]+)">',en)
