"""FastAPI application entry point."""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import APP_NAME, BASE_DIR, STORAGE_DIR
from .db.session import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("kc.app")

app = FastAPI(
    title=APP_NAME,
    version="1.0.0",
    description=(
        "Cloud knowledge storage for AI agents. Instructions sections are returned "
        "whole on every request; Memory sections are searched semantically and "
        "return only the relevant fragments."
    ),
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")

from .api import (  # noqa: E402  (import after app creation is intentional)
    agent, analytics, auth, files, keys, mcp, schemas_tools, sections,
)

app.include_router(auth.router)
app.include_router(sections.router)
app.include_router(files.router)
app.include_router(agent.router)
app.include_router(keys.router)
app.include_router(analytics.router)
app.include_router(schemas_tools.router)
app.include_router(mcp.router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Last line of defence: log the detail, return a safe message.

    Internal exception text can carry file paths and query fragments, so it is
    logged server-side and never echoed to the caller.
    """
    log.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        {"detail": "Internal server error. The incident has been logged."},
        status_code=500,
    )


@app.on_event("startup")
def on_startup() -> None:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    init_db()

    # Load the embedding model now (~1.3 s) instead of making the first user
    # request pay for it. Done in a thread so the port opens immediately.
    def _warm():
        try:
            from .services.embed import warmup
            info = warmup()
            log.info("embedding model warm (dim=%s)", info["dim"])
        except Exception as exc:              # degraded, not fatal: /api/health reports it
            log.warning("embedding warmup failed: %s", exc)

    threading.Thread(target=_warm, daemon=True).start()
    log.info("%s ready", APP_NAME)


@app.get("/api/health")
def health():
    from sqlalchemy import text
    from .db.session import engine

    checks = {"database": False, "pgvector": False, "embeddings": False}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            checks["database"] = True
            checks["pgvector"] = bool(conn.execute(
                text("SELECT 1 FROM pg_extension WHERE extname='vector'")
            ).first())
    except Exception as exc:
        log.warning("health db check failed: %s", exc)

    try:
        from .services.embed import warmup
        checks["embeddings"] = warmup()["ok"]
    except Exception as exc:
        log.warning("health embed check failed: %s", exc)

    ok = all(checks.values())
    return JSONResponse(
        {"status": "ok" if ok else "degraded", "checks": checks},
        status_code=200 if ok else 503,
    )


# --- SPA shell ------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "app_name": APP_NAME})


@app.get("/{path:path}", response_class=HTMLResponse)
def spa_fallback(path: str, request: Request):
    """Client-side routing: any non-API path returns the shell."""
    if path.startswith(("api/", "mcp", "static/")):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    return templates.TemplateResponse("index.html", {"request": request, "app_name": APP_NAME})
