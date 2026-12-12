from __future__ import annotations

import shutil
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import is_local_auth_enabled, require_studio_auth
from app.core.config import BACKUPS_DIR, STORAGE_ROOT, settings
from app.core.security import get_secret_store
from app.database.session import get_db
from app.models.entities import ApplicationSetting, AuditLog
from app.schemas.models import GoogleOAuthConfigIn, SettingsUpdateIn
from app.services.oauth.google_oauth import has_google_client_config, save_google_client_config
from app.services.whop.client import get_whop_token
from app.services.youtube.uploader import get_throttle_config

router = APIRouter(prefix="/api/settings", tags=["settings"], dependencies=[Depends(require_studio_auth)])


def _get_bool(db: Session, key: str, default: bool) -> bool:
    row = db.get(ApplicationSetting, key)
    if row and isinstance(row.value_json, bool):
        return row.value_json
    return default


def _get_str(db: Session, key: str, default: str) -> str:
    row = db.get(ApplicationSetting, key)
    if row and isinstance(row.value_json, str):
        return row.value_json
    return default


def _set_setting(db: Session, key: str, value) -> None:
    row = db.get(ApplicationSetting, key)
    if row:
        row.value_json = value
    else:
        db.add(ApplicationSetting(key=key, value_json=value))


@router.get("")
def get_all_settings(db: Session = Depends(get_db)):
    store = get_secret_store()
    cid = store.get_secret("google_client_id") or settings.google_client_id
    redir = store.get_secret("google_redirect_uri") or settings.google_redirect_uri
    return {
        "default_timezone": _get_str(db, "default_timezone", settings.default_timezone),
        "dry_run_mode": _get_bool(db, "dry_run_mode", settings.dry_run_mode),
        "desktop_notifications_enabled": _get_bool(
            db, "desktop_notifications_enabled", settings.desktop_notifications_enabled
        ),
        "studio_auth_enabled": is_local_auth_enabled(db),
        "throttling": get_throttle_config(db),
        "google_oauth_configured": has_google_client_config(),
        "google_client_id": cid[:12] + "..." if len(cid) > 12 else cid,
        "google_redirect_uri": redir,
        "whop_connected": bool(get_whop_token()),
    }


@router.put("")
def update_settings(payload: SettingsUpdateIn, db: Session = Depends(get_db)):
    if payload.default_timezone is not None:
        _set_setting(db, "default_timezone", payload.default_timezone)
    if payload.dry_run_mode is not None:
        _set_setting(db, "dry_run_mode", payload.dry_run_mode)
    if payload.desktop_notifications_enabled is not None:
        _set_setting(db, "desktop_notifications_enabled", payload.desktop_notifications_enabled)
    if payload.studio_auth_enabled is not None:
        _set_setting(db, "studio_auth_enabled", payload.studio_auth_enabled)
    if payload.studio_auth_password:
        _set_setting(db, "studio_auth_password_hash", {"password": payload.studio_auth_password})

    throttle = get_throttle_config(db)
    if payload.max_concurrent_uploads is not None:
        throttle["max_concurrent_uploads"] = max(1, payload.max_concurrent_uploads)
    if payload.upload_delay_seconds is not None:
        throttle["upload_delay_seconds"] = max(0, payload.upload_delay_seconds)
    if payload.max_uploads_per_hour is not None:
        throttle["max_uploads_per_hour"] = max(1, payload.max_uploads_per_hour)
    if payload.default_daily_upload_limit is not None:
        throttle["default_daily_upload_limit"] = max(1, payload.default_daily_upload_limit)
    _set_setting(db, "upload_throttling", throttle)
    db.commit()
    return {"ok": True}


@router.post("/google-oauth")
def save_google_oauth(payload: GoogleOAuthConfigIn):
    save_google_client_config(payload.client_id, payload.client_secret, payload.redirect_uri)
    return {"ok": True, "google_oauth_configured": has_google_client_config()}


@router.post("/backup")
def create_backup():
    db_file = STORAGE_ROOT / "studio.db"
    if not db_file.exists():
        return {"ok": False, "message": "Database file not found."}
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest = BACKUPS_DIR / f"studio_backup_{ts}.db"
    shutil.copy2(db_file, dest)
    return {"ok": True, "backup_path": str(dest)}


@router.get("/audit-logs")
def list_audit_logs(db: Session = Depends(get_db)):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(150).all()
    return {
        "logs": [
            {
                "id": l.id,
                "actor": l.actor,
                "action": l.action,
                "entity_type": l.entity_type,
                "entity_id": l.entity_id,
                "details": l.details_json,
                "created_at": l.created_at,
            }
            for l in logs
        ]
    }
