"""Release checks run through the same pytest entry point as the offline suite."""
import ast
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import pytest

from nodetools_runtime.core.products import PRODUCTS
from nodetools_runtime.support.generate import main

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "nodetools_runtime"
SCRIPTS = "ibswhc ibswmon spxswhc spxswmon gen_hosts.sh gen_passwd.sh".split()


def test_package_layout_and_compatibility():
    assert {p.stem for p in PACKAGE.glob("*.py")} == {"__init__", "cli", "config", "errors"}
    for path in PACKAGE.rglob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), str(path), feature_version=(3, 8))
    keys = [(p.vendor, p.platform, p.name) for p in PRODUCTS]
    assert len(keys) == len(set(keys))
    main(["--check"])


def test_qualification_tasks():
    folder = ROOT / "docs/templates"
    for suffix in (".md", ".en.md"):
        procedure = "procedure" + suffix
        index = (folder / procedure).read_text(encoding="utf-8")
        for task in ("new-model-onboarding", "existing-model-extension", "model-revalidation",
                     "firmware-compatibility", "capability-extension", "offline-regression"):
            assert task + suffix in index
            assert procedure in (folder / (task + suffix)).read_text(encoding="utf-8")


@pytest.mark.skipif(not (os.getenv("GITHUB_ACTIONS") or os.getenv("CHECK_WHEEL")),
                    reason="release build requires pip and build dependencies")
def test_clean_wheel(tmp_path):
    source = tmp_path / "source"
    shutil.copytree(PACKAGE, source / PACKAGE.name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in SCRIPTS + ["pyproject.toml", "README.md", "LICENSE"]:
        if (ROOT / name).exists():
            shutil.copy2(ROOT / name, source)
    flags = [] if os.getenv("GITHUB_ACTIONS") else ["--no-build-isolation"]
    pip = [sys.executable, "-m", "pip"]
    subprocess.run(pip + ["wheel", "--no-deps", *flags, "-w", ".", "source/"],
                   cwd=tmp_path, check=True)
    wheel, = tmp_path.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        assert {n for n in names if n.endswith(".py")} == {
            p.relative_to(ROOT).as_posix() for p in PACKAGE.rglob("*.py")}
        for script in SCRIPTS:
            assert any(n.endswith("/scripts/" + script) for n in names)
        for path in ("support/support-evidence.json", "oem/vendors/dell/hgx/ins-racadm.sh",
                     "oem/vendors/lenovo/hgx/ins-onecli.sh"):
            assert "nodetools_runtime/" + path in names
    subprocess.run(pip + ["install", "--no-index", "--no-deps", "--target", "installed", str(wheel)],
                   cwd=tmp_path, check=True)
    subprocess.run([sys.executable, "-I", "-c", """
import importlib, pathlib, pkgutil, sys
root = pathlib.Path("installed").resolve()
sys.path.insert(0, str(root))
import nodetools_runtime as package
assert root in pathlib.Path(package.__file__).parents
for module in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
    if not module.name.endswith(".__main__"):
        importlib.import_module(module.name)
from nodetools_runtime.support import records
assert list(records())
"""], cwd=tmp_path, check=True)
