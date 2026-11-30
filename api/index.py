"""Vercel Python serverless entrypoint for the RelayGate FastAPI backend."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

os.environ.setdefault("RELAYGATE_PROJECT_PATH", "/tmp/relaygate-workspace")

from relaygate.api.app import create_app  # noqa: E402

app = create_app()
