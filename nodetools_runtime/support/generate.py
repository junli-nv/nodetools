"""Regenerate the installed evidence subset and the published platform table."""
import sys
import json
from pathlib import Path

from . import records


def artifacts(root):
    docs = root / "docs"
    fields = ("configuration", "model", "bmc_firmware", "capability")
    source = json.loads((docs / "certified-reads.json").read_text(encoding="utf-8"))
    evidence = [{key: row[key] for key in fields}
                for row in source["records"] if row["status"] == "verified"]
    target = root / "nodetools_runtime/support/support-evidence.json"
    yield target, json.dumps(evidence, ensure_ascii=False, indent=2) + "\n"
    doc = docs / "SUPPORTED_PLATFORMS.md"
    marker = "<!-- Generated from: ./nodetools inventory platforms --json -->"
    before, section = doc.read_text(encoding="utf-8").split(marker)
    table, after = section.strip("\n").split("\n\n", 1)
    lines = table.splitlines()[:2]
    for row in records(evidence):
        values = [row[k] for k in ("platform", "oem", "role", "generation", "model")]
        values.extend([row["firmware"] or "-", row["status"], ",".join(row["verified_capabilities"])])
        lines.append("| " + " | ".join(values) + " |")
    yield doc, before + marker + "\n" + "\n".join(lines) + "\n\n" + after + "\n"


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (["-h"], ["--help"]):
        print(__doc__, "Use --check to verify without writing.")
        return
    if args not in ([], ["--check"]):
        raise SystemExit("Usage: python -m nodetools_runtime.support.generate [--check]")
    root = Path(__file__).resolve().parents[2]
    stale = []
    for path, content in list(artifacts(root)):
        if path.exists() and path.read_text(encoding="utf-8") == content:
            continue
        if args:
            stale.append(str(path))
        else:
            path.write_text(content, encoding="utf-8")
    if stale:
        raise SystemExit("Regenerate support artifacts: " + ", ".join(stale))


if __name__ == "__main__":
    main()
