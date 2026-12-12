from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.deps import is_local_auth_enabled, require_studio_auth, verify_local_credentials
from app.core.security import create_session_token
from app.database.session import get_db
from app.schemas.models import LoginRequest
from app.services.audit import record_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/status")
def auth_status(db: Session = Depends(get_db)):
    return {"auth_enabled": is_local_auth_enabled(db)}


@router.post("/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    if not verify_local_credentials(db, payload.username, payload.password):
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    token = create_session_token(payload.username)
    response.set_cookie(
        key="studio_session",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=86400 * 7,
    )
    record_audit(db, action="dashboard_login", actor=payload.username)
    db.commit()
    return {"ok": True, "token": token, "username": payload.username}


@router.post("/logout")
def logout(response: Response, user: str = Depends(require_studio_auth)):
    response.delete_cookie("studio_session")
    return {"ok": True, "user": user}
