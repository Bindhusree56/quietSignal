"""Root package shim allowing `uvicorn app.main:app` from repository root."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_DIR = _REPO_ROOT / "backend"
_BACKEND_APP = _BACKEND_DIR / "app"

if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

if _BACKEND_APP.is_dir():
    __path__.insert(0, str(_BACKEND_APP))
