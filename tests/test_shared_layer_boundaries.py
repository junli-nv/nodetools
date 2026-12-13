"""Prevent vendor implementations from leaking into shared execution layers."""
import ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_shared_layers_do_not_import_vendor_implementations():
    for folder in ("caps","subjects","transport"):
        for path in (ROOT/"nodetools_runtime"/folder).glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node,ast.ImportFrom):
                    assert not (node.module or "").startswith("nodetools_runtime.oem.vendors."),path
                    assert not (node.level and (node.module or "").startswith("oem.vendors.")),path
            assert "/Oem/Supermicro/FixedBootOrder" not in path.read_text()
    assert not (ROOT/"nodetools_runtime/subjects/hpe_accounts.py").exists()
    assert not (ROOT/"nodetools_runtime/transport/racadm.py").exists()
    assert not (ROOT/"nodetools_runtime/caps/nvos.py").exists()
