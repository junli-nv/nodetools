"""Prevent vendor implementations from leaking into shared execution layers."""
import ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_shared_layers_do_not_import_vendor_implementations():
    for folder in ("caps", "subjects", "transport", "commands", "core", "audit", "support"):
        for path in (ROOT/"nodetools_runtime"/folder).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [(node.module or "") + "." + alias.name for alias in node.names]
                else:
                    continue
                for name in names:
                    assert ".oem.vendors." not in "." + name + ".", (path, name)
            assert "/Oem/Supermicro/FixedBootOrder" not in path.read_text()
    assert not (ROOT/"nodetools_runtime/subjects/hpe_accounts.py").exists()
    assert not (ROOT/"nodetools_runtime/transport/racadm.py").exists()
    assert not (ROOT/"nodetools_runtime/caps/nvos.py").exists()
