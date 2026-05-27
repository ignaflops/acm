from __future__ import annotations

"""Path bootstrap for telegram scripts. Same shape as mission-control/_bootstrap.py."""

import os
import sys
from pathlib import Path


def add_main_scripts_to_path() -> Path:
    here = Path(__file__).resolve().parent
    candidates = [
        Path(os.environ.get("CC_INSTALL_DIR", "")) / "scripts" if os.environ.get("CC_INSTALL_DIR") else None,
        here.parents[3] / "scripts",
        here.parents[2] / "scripts",
        here.parents[1] / "scripts",
    ]
    for cand in candidates:
        if cand and (cand / "db.py").exists():
            sys.path.insert(0, str(cand))
            return cand
    raise RuntimeError("could not locate main scripts/ directory")


SCRIPTS_DIR = add_main_scripts_to_path()
