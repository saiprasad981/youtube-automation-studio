from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import (
    routes_accounts,
    routes_ai,
    routes_auth,
    routes_campaigns,
    routes_dashboard,
    routes_notifications,
    routes_schedules,
    routes_settings,
    routes_uploads,
    routes_videos,
)
from app.core.config import STUDIO_ROOT, settings
from app.core.logging_config import setup_logging
from app.database.session import init_db
from app.workers.manager import supervisor

logger = setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    supervisor.start()
    logger.info("YouTube Automation Studio backend started.")
    try:
        yield
    finally:
        supervisor.stop()
        logger.info("YouTube Automation Studio backend shut down cleanly.")


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (
    routes_auth.router,
    routes_dashboard.router,
    routes_accounts.router,
    routes_videos.router,
    routes_ai.router,
    routes_uploads.router,
    routes_schedules.router,
    routes_campaigns.router,
    routes_notifications.router,
    routes_settings.router,
):
    app.include_router(router)


# Alias routes matching Google OAuth redirect URIs (/api/oauth/youtube/callback & /api/v1/oauth/youtube/callback)
from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session
from app.database.session import get_db


@app.get("/api/oauth/youtube/callback", tags=["accounts"])
@app.get("/api/v1/oauth/youtube/callback", tags=["accounts"])
def oauth_youtube_callback_alias(
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return routes_accounts.oauth_callback(request=request, code=code, state=state, error=error, db=db)

# Serve built frontend bundle with SPA fallback if present (single-server production mode on Windows)
dist_dir = STUDIO_ROOT / "frontend" / "dist"
if dist_dir.exists() and dist_dir.is_dir():
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (dist_dir / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(dist_dir.resolve())):
            return FileResponse(candidate)
        return FileResponse(dist_dir / "index.html")
