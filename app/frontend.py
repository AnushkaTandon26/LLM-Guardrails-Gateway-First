from __future__ import annotations

from pathlib import Path

from fastapi.responses import FileResponse


FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"


def index_response() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")
