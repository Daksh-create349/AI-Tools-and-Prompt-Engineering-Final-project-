"""Same-origin serving entry point for a hosted CityCare preview."""

import os
import shutil
from pathlib import Path

from fastapi import Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .main import create_app

ROOT = Path(__file__).resolve().parents[1]
frontend = ROOT / "frontend" / "dist"
allowed_hosts = [
    host.strip()
    for host in os.environ.get("CITYCARE_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

if not (frontend / "index.html").is_file():
    raise RuntimeError("Build the frontend before starting the CityCare preview.")
if not allowed_hosts or "*" in allowed_hosts:
    raise RuntimeError("CITYCARE_ALLOWED_HOSTS must list specific hostnames.")

database = Path(os.environ.get("CITYCARE_DATABASE_PATH", ROOT / "data" / "citycare.sqlite3"))
seed_db = ROOT / "data" / "demo" / "workflow_qa.sqlite3"
if not database.exists() and seed_db.is_file():
    database.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(seed_db, database)

app = create_app(database, docs_enabled=False, auto_process_public=True)


@app.middleware("http")
async def protect_response(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; font-src 'self'; "
        "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif request.url.path.startswith("/assets/") and response.status_code in {200, 304}:
        # Vite names build artifacts by content hash.
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
