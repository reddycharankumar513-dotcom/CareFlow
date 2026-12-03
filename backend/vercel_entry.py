"""Vercel entry point: include both backend/app and the shared root ai_engine package."""

import sys
from pathlib import Path

_backend = str(Path(__file__).resolve().parent)
if _backend not in sys.path:
    sys.path.insert(0, _backend)

from app.main import app  # noqa: E402, F401
