from __future__ import annotations

import hmac
from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import verify_session_token
from app.database.session import get_db
from app.models.entities import ApplicationSetting


def is_local_auth_enabled(db: Session) -> bool:
    row = db.get(ApplicationSetting, "studio_auth_enabled")
    if row and isinstance(row.value_json, bool):
        return row.value_json
    return settings.studio_auth_enabled


def require_studio_auth(
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
    studio_session: str | None = Cookie(default=None),
) -> str:
    if not is_local_auth_enabled(db):
        return "local_user"

    token = studio_session
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()

    user = verify_session_token(token or "")
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Local dashboard authentication required.",
        )
    return user


def verify_local_credentials(db: Session, username: str, password: str) -> bool:
    stored_pw_row = db.get(ApplicationSetting, "studio_auth_password_hash")
    expected_user = settings.studio_auth_username
    expected_pw = settings.studio_auth_password
    if stored_pw_row and isinstance(stored_pw_row.value_json, dict):
        expected_pw = stored_pw_row.value_json.get("password", expected_pw)
    return hmac.compare_digest(username, expected_user) and hmac.compare_digest(password, expected_pw)
