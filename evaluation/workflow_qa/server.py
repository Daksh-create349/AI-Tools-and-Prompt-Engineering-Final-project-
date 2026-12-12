"""Isolated persistent QA queue backed by the normal CityCare FastAPI workflow."""
from fastapi.staticfiles import StaticFiles

from backend.main import create_app
from backend.model_client import ROOT

app = create_app(ROOT / "data/workflow_qa.sqlite3", interval_s=4.5, telegram_enabled=False)

frontend = ROOT / "frontend/dist"
if (frontend / "index.html").is_file():
    app.mount("/", StaticFiles(directory=frontend, html=True), name="demo")
