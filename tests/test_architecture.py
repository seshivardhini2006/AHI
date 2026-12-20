"""Architectural boundary tests for Stage 2."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src" / "ahi"


def test_domain_and_engineering_do_not_import_wntr() -> None:
    for package in ("domain", "engineering"):
        for path in (SOURCE_ROOT / package).rglob("*.py"):
            for line in path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                assert not stripped.startswith(("import wntr", "from wntr")), (
                    f"{path} must not import WNTR"
                )


def test_wntr_import_is_confined_to_the_adapter() -> None:
    offenders: list[str] = []
    for path in SOURCE_ROOT.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if any(token in text for token in ("import wntr", "from wntr")):
            offenders.append(path.relative_to(SOURCE_ROOT).as_posix())
    assert offenders == ["simulation/epanet.py"], offenders


def test_importing_domain_and_engineering_does_not_load_wntr() -> None:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(PROJECT_ROOT / "src")
    code = (
        "import sys\n"
        "import ahi.domain\n"
        "import ahi.engineering\n"
        "loaded = sorted(name for name in sys.modules if name == 'wntr' "
        "or name.startswith('wntr.'))\n"
        "print(loaded)\n"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    assert completed.stdout.strip() == "[]"
