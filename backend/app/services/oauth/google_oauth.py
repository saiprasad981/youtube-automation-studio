from __future__ import annotations

import json
import logging
import os
import secrets

os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")
from datetime import datetime, timezone
from typing import Any

import httpx
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_secret_store
from app.models.entities import YouTubeAccount
from app.services.audit import record_audit
from app.services.notifications.notifier import create_notification

logger = logging.getLogger("studio.oauth")

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

# In-memory CSRF state store for active OAuth handshakes: state -> metadata
_PENDING_OAUTH_STATES: dict[str, dict[str, Any]] = {}


def get_google_client_config() -> dict[str, Any]:
    store = get_secret_store()
    client_id = store.get_secret("google_client_id") or settings.google_client_id
    client_secret = store.get_secret("google_client_secret") or settings.google_client_secret
    redirect_uri = store.get_secret("google_redirect_uri") or settings.google_redirect_uri
    if not client_id or not client_secret:
        raise ValueError(
            "Google OAuth Client ID and Client Secret are not configured. "
            "Configure them in Settings -> Google Cloud OAuth or in .env."
        )
    return {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [redirect_uri],
        }
    }


def save_google_client_config(client_id: str, client_secret: str, redirect_uri: str | None = None) -> None:
    store = get_secret_store()
    store.set_secret("google_client_id", client_id.strip())
    store.set_secret("google_client_secret", client_secret.strip())
    if redirect_uri:
        store.set_secret("google_redirect_uri", redirect_uri.strip())


def has_google_client_config() -> bool:
    store = get_secret_store()
    cid = store.get_secret("google_client_id") or settings.google_client_id
    csec = store.get_secret("google_client_secret") or settings.google_client_secret
    return bool(cid and csec)


def create_oauth_authorization_url(
    reconnect_account_id: str | None = None,
    override_redirect_uri: str | None = None,
) -> tuple[str, str]:
    client_config = get_google_client_config()
    redirect_uri = override_redirect_uri or client_config["web"]["redirect_uris"][0]
    flow = Flow.from_client_config(
        client_config,
        scopes=YOUTUBE_SCOPES,
        redirect_uri=redirect_uri,
    )
    state = secrets.token_urlsafe(24)
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent select_account",
        state=state,
    )
    _PENDING_OAUTH_STATES[state] = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reconnect_account_id": reconnect_account_id,
        "redirect_uri": redirect_uri,
        "code_verifier": getattr(flow, "code_verifier", None),
    }
    return auth_url, state


def _credentials_to_dict(creds: Credentials) -> dict[str, Any]:
    expiry = None
    if creds.expiry:
        exp = creds.expiry
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        expiry = exp.isoformat()
    return {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": list(creds.scopes or YOUTUBE_SCOPES),
        "expiry": expiry,
    }


def _dict_to_credentials(data: dict[str, Any]) -> Credentials:
    expiry = None
    if data.get("expiry"):
        expiry = datetime.fromisoformat(data["expiry"])
        if expiry.tzinfo is not None:
            expiry = expiry.astimezone(timezone.utc).replace(tzinfo=None)
    return Credentials(
        token=data.get("token"),
        refresh_token=data.get("refresh_token"),
        token_uri=data.get("token_uri") or "https://oauth2.googleapis.com/token",
        client_id=data.get("client_id"),
        client_secret=data.get("client_secret"),
        scopes=data.get("scopes") or YOUTUBE_SCOPES,
        expiry=expiry,
    )


def exchange_oauth_callback(db: Session, code: str, state: str) -> YouTubeAccount:
    state_meta = _PENDING_OAUTH_STATES.pop(state, None)
    if state_meta is None:
        raise ValueError("Invalid or expired OAuth state parameter. Please restart account connection.")

    client_config = get_google_client_config()
    redirect_uri = state_meta.get("redirect_uri") or client_config["web"]["redirect_uris"][0]
    flow = Flow.from_client_config(
        client_config,
        scopes=YOUTUBE_SCOPES,
        state=state,
        redirect_uri=redirect_uri,
    )
    if state_meta.get("code_verifier"):
        flow.code_verifier = state_meta["code_verifier"]
    flow.fetch_token(code=code)
    creds = flow.credentials

    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    channels_resp = youtube.channels().list(part="snippet,contentDetails,status", mine=True).execute()
    items = channels_resp.get("items", [])
    if not items:
        raise ValueError("No YouTube channel found for this Google account. Create a YouTube channel first.")

    channel = items[0]
    channel_id = channel["id"]
    snippet = channel.get("snippet", {})
    channel_title = snippet.get("title") or channel_id
    custom_url = snippet.get("customUrl")
    channel_url = (
        f"https://www.youtube.com/{custom_url}"
        if custom_url and custom_url.startswith("@")
        else f"https://www.youtube.com/channel/{channel_id}"
    )
    thumbs = snippet.get("thumbnails", {})
    thumb_url = (
        thumbs.get("high", {}).get("url")
        or thumbs.get("medium", {}).get("url")
        or thumbs.get("default", {}).get("url")
    )

    store = get_secret_store()
    cred_dict = _credentials_to_dict(creds)
    expires_at = datetime.fromisoformat(cred_dict["expiry"]) if cred_dict.get("expiry") else None

    account = db.query(YouTubeAccount).filter(YouTubeAccount.channel_id == channel_id).first()
    if account is None and state_meta.get("reconnect_account_id"):
        account = db.get(YouTubeAccount, state_meta["reconnect_account_id"])

    if account:
        # Preserve existing refresh_token if Google omitted it on reconnect
        if not cred_dict.get("refresh_token") and account.encrypted_credentials:
            try:
                old_dict = store.decrypt_json(account.encrypted_credentials)
                if old_dict.get("refresh_token"):
                    cred_dict["refresh_token"] = old_dict["refresh_token"]
            except Exception:
                pass
        account.channel_id = channel_id
        account.channel_title = channel_title
        account.channel_url = channel_url
        account.thumbnail_url = thumb_url
        account.encrypted_credentials = store.encrypt_json(cred_dict)
        account.token_expires_at = expires_at
        account.scopes = cred_dict["scopes"]
        account.status = "connected"
        account.last_error = None
        account.last_checked_at = datetime.now(timezone.utc)
    else:
        account = YouTubeAccount(
            channel_id=channel_id,
            channel_title=channel_title,
            channel_url=channel_url,
            thumbnail_url=thumb_url,
            encrypted_credentials=store.encrypt_json(cred_dict),
            token_expires_at=expires_at,
            scopes=cred_dict["scopes"],
            status="connected",
            last_checked_at=datetime.now(timezone.utc),
        )
        db.add(account)

    db.flush()
    record_audit(
        db,
        action="youtube_account_connected",
        entity_type="youtube_account",
        entity_id=account.id,
        details={"channel_id": channel_id, "channel_title": channel_title},
    )
    create_notification(
        db,
        category="oauth",
        severity="success",
        title="YouTube Channel Connected",
        message=f"Connected channel '{channel_title}' ({channel_id}).",
        related_entity_type="youtube_account",
        related_entity_id=account.id,
        trigger_desktop=False,
    )
    db.commit()
    db.refresh(account)
    return account


def get_account_credentials(db: Session, account: YouTubeAccount) -> Credentials:
    """Decrypt and refresh OAuth credentials strictly for the given account."""
    if account.status == "disconnected" or not account.encrypted_credentials:
        raise ValueError(f"Account '{account.channel_title}' is disconnected.")

    store = get_secret_store()
    cred_dict = store.decrypt_json(account.encrypted_credentials)
    creds = _dict_to_credentials(cred_dict)

    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(GoogleAuthRequest())
            updated = _credentials_to_dict(creds)
            account.encrypted_credentials = store.encrypt_json(updated)
            account.token_expires_at = (
                datetime.fromisoformat(updated["expiry"]) if updated.get("expiry") else None
            )
            account.status = "connected"
            account.last_error = None
            account.last_checked_at = datetime.now(timezone.utc)
            db.commit()
        except RefreshError as exc:
            account.status = "revoked"
            account.last_error = str(exc)
            account.last_checked_at = datetime.now(timezone.utc)
            create_notification(
                db,
                category="oauth",
                severity="error",
                title="YouTube OAuth Token Expired/Revoked",
                message=f"Channel '{account.channel_title}' requires reconnection: {exc}",
                action_url="/accounts",
                related_entity_type="youtube_account",
                related_entity_id=account.id,
            )
            db.commit()
            raise ValueError(f"OAuth refresh failed for '{account.channel_title}': {exc}") from exc
    elif creds.expired and not creds.refresh_token:
        account.status = "expired"
        account.last_error = "Access token expired and no refresh token is stored. Reconnect required."
        db.commit()
        raise ValueError(account.last_error)

    return creds


def get_youtube_client(db: Session, account: YouTubeAccount):
    """Build an isolated Google YouTube Data API v3 client for this single account."""
    creds = get_account_credentials(db, account)
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def refresh_account_status(db: Session, account: YouTubeAccount) -> YouTubeAccount:
    try:
        yt = get_youtube_client(db, account)
        resp = yt.channels().list(part="snippet", mine=True).execute()
        items = resp.get("items", [])
        if items:
            snippet = items[0].get("snippet", {})
            account.channel_title = snippet.get("title") or account.channel_title
            thumbs = snippet.get("thumbnails", {})
            account.thumbnail_url = (
                thumbs.get("high", {}).get("url")
                or thumbs.get("medium", {}).get("url")
                or account.thumbnail_url
            )
        account.status = "connected"
        account.last_error = None
        account.last_checked_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        account.last_error = str(exc)
        if account.status == "connected":
            account.status = "error"
        account.last_checked_at = datetime.now(timezone.utc)
        db.commit()
    return account


def fetch_channel_playlists(db: Session, account: YouTubeAccount) -> list[dict[str, str]]:
    yt = get_youtube_client(db, account)
    resp = yt.playlists().list(part="snippet", mine=True, maxResults=50).execute()
    return [
        {"id": item["id"], "title": item.get("snippet", {}).get("title", item["id"])}
        for item in resp.get("items", [])
    ]


def disconnect_account(db: Session, account: YouTubeAccount, revoke_remote: bool = True) -> YouTubeAccount:
    store = get_secret_store()
    if revoke_remote and account.encrypted_credentials:
        try:
            cred_dict = store.decrypt_json(account.encrypted_credentials)
            token = cred_dict.get("refresh_token") or cred_dict.get("token")
            if token:
                httpx.post(
                    "https://oauth2.googleapis.com/revoke",
                    params={"token": token},
                    timeout=10.0,
                )
        except Exception as exc:
            logger.warning("Remote token revoke warning for %s: %s", account.channel_id, exc)

    account.encrypted_credentials = ""
    account.status = "disconnected"
    account.token_expires_at = None
    account.last_error = None
    record_audit(
        db,
        action="youtube_account_disconnected",
        entity_type="youtube_account",
        entity_id=account.id,
        details={"channel_id": account.channel_id, "channel_title": account.channel_title},
    )
    db.commit()
    return account
