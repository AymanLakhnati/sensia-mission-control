"""Entry point for the hosted demo (Docker / Render).

Same API as app.main, plus the static frontend served from STATIC_DIR, so the
UI and the API share one origin: one URL, no CORS. Local dev still uses app.main.
Run: uvicorn app.hosted:app --host 0.0.0.0 --port $PORT
"""

import os
from pathlib import Path

from fastapi.staticfiles import StaticFiles

from app.main import app

_static = Path(os.getenv("STATIC_DIR", "/app/static"))
if _static.is_dir():
    # Mounted after every /api route, so the API always wins.
    app.mount("/", StaticFiles(directory=_static, html=True), name="frontend")
