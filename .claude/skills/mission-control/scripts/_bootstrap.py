from __future__ import annotations

"""Path bootstrap for mission-control scripts.

After install, the main scripts live at $CC_INSTALL_DIR/scripts/. In the
source tree they live at <repo>/scripts/. This module sets sys.path so the
sibling scripts (db.py, sync_sessions.py, etc.) are importable from
.claude/skills/mission-control/scripts/.
"""

import os
import sys
from pathlib import Path


def add_main_scripts_to_path() -> Path:
    here = Path(__file__).resolve().parent
    # Search up for a `scripts/db.py` sibling.
    candidates = [
        Path(os.environ.get("CC_INSTALL_DIR", "")) / "scripts" if os.environ.get("CC_INSTALL_DIR") else None,
        here.parents[3] / "scripts",   # repo layout: ccc/.claude/skills/mission-control/scripts
        here.parents[2] / "scripts",   # installed: ~/.command-center/.claude/skills/mission-control/scripts
        here.parents[1] / "scripts",
    ]
    for cand in candidates:
        if cand and (cand / "db.py").exists():
            sys.path.insert(0, str(cand))
            return cand
    raise RuntimeError("could not locate main scripts/ directory")


SCRIPTS_DIR = add_main_scripts_to_path()
