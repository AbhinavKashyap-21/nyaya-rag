"""CLI entrypoint wrapper allowing `python -m backend.app.run_evals`."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_BACKEND_DIR = Path(__file__).resolve().parent.parent
for _p in (_REPO_ROOT, _BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from evals.run_evals import main  # noqa: E402

if __name__ == "__main__":
    main()
