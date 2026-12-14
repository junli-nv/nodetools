"""Run the GB300 field evidence against the current checkout without live devices."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("script", ["replay.py", "check_cases.py"])
def test_gb300_read_audit(script):
    path = ROOT / "docs/hardware/read-audit-20261214" / script
    subprocess.run(
        [sys.executable, str(path)], cwd=ROOT, check=True,
        env=dict(os.environ, PYTHONPATH=str(ROOT), PYTHONOPTIMIZE="0"),
    )
