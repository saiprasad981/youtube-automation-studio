from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_studio_auth
from app.database.session import get_db
from app.models.entities import (
    AIProvider,
    Notification,
    RewardSubmission,
    UploadHistory,
    UploadJob,
    Video,
    YouTubeAccount,
)
from app.workers.manager import supervisor

router = APIRouter(prefix="/api", tags=["dashboard"], dependencies=[Depends(require_studio_auth)])


@router.get("/health")
def health_check():
    return {"status": "ok", "workers": supervisor.get_health()}


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db)):
    accounts = db.query(YouTubeAccount).all()
    connected_accounts = sum(1 for a in accounts if a.status == "connected")
    total_videos = db.query(Video).count()

    jobs = db.query(UploadJob).order_by(UploadJob.created_at.desc()).all()
    waiting_upload = sum(1 for j in jobs if j.status == "upload_pending")
    uploading_in_progress = sum(1 for j in jobs if j.status in ("uploading", "processing"))
    successfully_uploaded = sum(
        1 for j in jobs if j.status in ("uploaded_private", "scheduled", "publicly_published")
    )
    scheduled_count = sum(1 for j in jobs if j.status == "scheduled")
    public_count = sum(1 for j in jobs if j.status == "publicly_published")
    failed_jobs_list = [j for j in jobs if j.status == "failed"]

    subs = db.query(RewardSubmission).order_by(RewardSubmission.created_at.desc()).all()
    pending_subs = sum(
        1
        for s in subs
        if s.status in ("waiting_for_publication", "waiting_for_submission", "submission_required", "submitting", "manual_action_required")
    )
    successful_subs = sum(1 for s in subs if s.status in ("submitted", "pending_review", "approved"))

    recent_uploads = db.query(UploadHistory).order_by(UploadHistory.created_at.desc()).limit(8).all()
    upcoming_scheduled = (
        db.query(UploadJob)
        .filter(UploadJob.status == "scheduled")
        .order_by(UploadJob.scheduled_publish_at.asc())
        .limit(8)
        .all()
    )
    active_jobs = [j for j in jobs if j.status in ("uploading", "processing", "upload_pending")][:10]
    submission_alerts = (
        db.query(RewardSubmission)
        .filter(RewardSubmission.status.in_(["waiting_for_submission", "submission_required", "manual_action_required", "failed"]))
        .order_by(RewardSubmission.deadline_at.asc())
        .limit(8)
        .all()
    )
    ai_providers = db.query(AIProvider).order_by(AIProvider.preferred_order.asc()).all()
    unread_notifications = db.query(Notification).filter(Notification.is_read.is_(False)).count()

    acct_map = {a.id: a.channel_title for a in accounts}

    return {
        "summary": {
            "connected_accounts": connected_accounts,
            "total_accounts": len(accounts),
            "total_videos": total_videos,
            "waiting_for_upload": waiting_upload,
            "uploads_in_progress": uploading_in_progress,
            "successfully_uploaded": successfully_uploaded,
            "scheduled_videos": scheduled_count,
            "publicly_published": public_count,
            "pending_submissions": pending_subs,
            "successful_submissions": successful_subs,
            "failed_jobs": len(failed_jobs_list),
            "unread_notifications": unread_notifications,
        },
        "recent_uploads": [
            {
                "id": h.id,
                "title": h.title,
                "channel": acct_map.get(h.account_id, h.account_id),
                "youtube_url": h.youtube_url,
                "status": h.status,
                "verified": h.verified,
                "created_at": h.created_at,
            }
            for h in recent_uploads
        ],
        "upcoming_scheduled": [
            {
                "id": j.id,
                "title": (j.metadata_snapshot_json or {}).get("title", "Untitled"),
                "channel": acct_map.get(j.account_id, j.account_id),
                "scheduled_publish_at": j.scheduled_publish_at,
                "dry_run": j.dry_run,
            }
            for j in upcoming_scheduled
        ],
        "active_jobs": [
            {
                "id": j.id,
                "title": (j.metadata_snapshot_json or {}).get("title", "Untitled"),
                "channel": acct_map.get(j.account_id, j.account_id),
                "status": j.status,
                "progress_pct": j.progress_pct,
                "upload_speed_bps": j.upload_speed_bps,
                "eta_seconds": j.eta_seconds,
                "dry_run": j.dry_run,
            }
            for j in active_jobs
        ],
        "submission_alerts": [
            {
                "id": s.id,
                "campaign_id": s.campaign_id,
                "youtube_url": s.youtube_url,
                "status": s.status,
                "deadline_at": s.deadline_at,
                "rejection_reason": s.rejection_reason,
            }
            for s in submission_alerts
        ],
        "failed_jobs": [
            {
                "id": j.id,
                "title": (j.metadata_snapshot_json or {}).get("title", "Untitled"),
                "channel": acct_map.get(j.account_id, j.account_id),
                "error_code": j.error_code,
                "error_message": j.error_message,
                "updated_at": j.updated_at,
            }
            for j in failed_jobs_list[:8]
        ],
        "account_health": [
            {
                "id": a.id,
                "channel_title": a.channel_title,
                "channel_id": a.channel_id,
                "thumbnail_url": a.thumbnail_url,
                "status": a.status,
                "token_expires_at": a.token_expires_at,
                "last_error": a.last_error,
            }
            for a in accounts
        ],
        "ai_provider_health": [
            {
                "id": p.id,
                "provider": p.provider,
                "nickname": p.nickname,
                "enabled": p.enabled,
                "masked_key": p.masked_key,
                "last_success_at": p.last_success_at,
                "last_error": p.last_error,
                "rate_limit_reset_at": p.rate_limit_reset_at,
            }
            for p in ai_providers
        ],
        "workers": supervisor.get_health(),
    }
