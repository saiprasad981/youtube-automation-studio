from __future__ import annotations

from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import require_studio_auth
from app.core.config import STUDIO_ROOT, settings
from app.database.session import get_db
from app.models.entities import YouTubeAccount
from app.services.oauth.google_oauth import (
    create_oauth_authorization_url,
    disconnect_account,
    exchange_oauth_callback,
    fetch_channel_playlists,
    has_google_client_config,
    refresh_account_status,
)

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


def _serialize_account(a: YouTubeAccount) -> dict:
    return {
        "id": a.id,
        "channel_id": a.channel_id,
        "channel_title": a.channel_title,
        "channel_url": a.channel_url,
        "thumbnail_url": a.thumbnail_url,
        "status": a.status,
        "token_expires_at": a.token_expires_at,
        "scopes": a.scopes,
        "last_error": a.last_error,
        "last_checked_at": a.last_checked_at,
        "daily_upload_limit": a.daily_upload_limit,
        "uploads_today": a.uploads_today,
        "created_at": a.created_at,
    }


@router.get("", dependencies=[Depends(require_studio_auth)])
def list_accounts(db: Session = Depends(get_db)):
    accounts = db.query(YouTubeAccount).order_by(YouTubeAccount.created_at.asc()).all()
    return {
        "oauth_configured": has_google_client_config(),
        "accounts": [_serialize_account(a) for a in accounts],
    }


@router.post("/oauth/start", dependencies=[Depends(require_studio_auth)])
def start_oauth(request: Request, reconnect_account_id: str | None = None):
    try:
        host = request.url.hostname or "127.0.0.1"
        override_redir = (
            f"http://{host}:{request.url.port or 8000}/api/oauth/youtube/callback"
            if host in ("127.0.0.1", "localhost")
            else None
        )
        auth_url, state = create_oauth_authorization_url(
            reconnect_account_id=reconnect_account_id,
            override_redirect_uri=override_redir,
        )
        return {"authorization_url": auth_url, "state": state}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/oauth/callback")
def oauth_callback(
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    dist_index = STUDIO_ROOT / "frontend" / "dist" / "index.html"
    if dist_index.exists() and settings.frontend_url == "http://127.0.0.1:5173":
        frontend_base = str(request.base_url).rstrip("/")
    else:
        frontend_base = settings.frontend_url.rstrip("/")
    if error:
        return RedirectResponse(url=f"{frontend_base}/accounts?oauth_error={quote(error)}")
    if not code or not state:
        return RedirectResponse(url=f"{frontend_base}/accounts?oauth_error={quote('Missing OAuth code or state')}")
    try:
        acct = exchange_oauth_callback(db, code=code, state=state)
        return RedirectResponse(
            url=f"{frontend_base}/accounts?connected={quote(acct.channel_title)}"
        )
    except Exception as exc:
        return RedirectResponse(url=f"{frontend_base}/accounts?oauth_error={quote(str(exc))}")


@router.post("/{account_id}/refresh", dependencies=[Depends(require_studio_auth)])
def refresh_account(account_id: str, db: Session = Depends(get_db)):
    acct = db.get(YouTubeAccount, account_id)
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found.")
    updated = refresh_account_status(db, acct)
    return _serialize_account(updated)


@router.get("/{account_id}/playlists", dependencies=[Depends(require_studio_auth)])
def list_playlists(account_id: str, db: Session = Depends(get_db)):
    acct = db.get(YouTubeAccount, account_id)
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found.")
    try:
        return {"playlists": fetch_channel_playlists(db, acct)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/{account_id}", dependencies=[Depends(require_studio_auth)])
def update_account_limits(account_id: str, daily_upload_limit: int = Query(ge=1, le=50), db: Session = Depends(get_db)):
    acct = db.get(YouTubeAccount, account_id)
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found.")
    acct.daily_upload_limit = daily_upload_limit
    db.commit()
    return _serialize_account(acct)


@router.delete("/{account_id}", dependencies=[Depends(require_studio_auth)])
def disconnect(account_id: str, revoke_remote: bool = True, db: Session = Depends(get_db)):
    acct = db.get(YouTubeAccount, account_id)
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found.")
    updated = disconnect_account(db, acct, revoke_remote=revoke_remote)
    return _serialize_account(updated)
