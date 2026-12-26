"""Serve the built React UI and the original API on one origin."""
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.main import app as api
from app.database.session import get_engine


def build_site(dist):
    dist = Path(dist)
    site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @site.middleware("http")
    async def protect(request, call_next):
        if request.method not in {"GET", "HEAD"} and request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Cross-site request rejected"}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith(("/api", "/mcp")):
            response.headers["Cache-Control"] = "no-store"
        if request.url.path == "/":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
            )
        return response

    @site.get("/")
    def home():
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    @site.get("/biryani.webp")
    def hero():
        return FileResponse(dist / "biryani.webp")

    @site.get("/ready")
    def ready():
        try:
            with get_engine().connect() as connection:
                for query in ("SELECT 1 FROM restaurants LIMIT 1", "SELECT 1 FROM dishes LIMIT 1"):
                    if not connection.scalar(text(query)):
                        raise ValueError("empty catalogue")
        except Exception:
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return {"status": "ready"}

    for name in ("assets", "plates"):
        site.mount("/" + name, StaticFiles(directory=dist / name))
    site.mount("/", api)
    return site


def create_app():
    from app.core.security import get_secret_key
    get_secret_key()
    if not os.getenv("DATABASE_URL"):
        raise RuntimeError("Missing DATABASE_URL")
    return build_site(Path(__file__).resolve().parents[2] / "frontend" / "dist")
