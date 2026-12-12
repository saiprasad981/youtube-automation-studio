from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import require_studio_auth
from app.database.session import get_db
from app.models.entities import UploadHistory, UploadJob, Video, YouTubeAccount
from app.schemas.models import BulkUploadCreateIn
from app.services.oauth.google_oauth import get_youtube_client
from app.services.whop.submission_manager import on_video_became_public
from app.services.youtube.uploader import (
    create_upload_job,
    get_throttle_config,
    verify_uploaded_video,
)
from app.workers.manager import supervisor

router = APIRouter(prefix="/api/uploads", tags=["uploads"], dependencies=[Depends(require_studio_auth)])


def _serialize_job(j: UploadJob, acct_map: dict[str, str], vid_map: dict[str, str]) -> dict:
    return {
        "id": j.id,
        "video_id": j.video_id,
        "video_filename": vid_map.get(j.video_id, j.video_id),
        "account_id": j.account_id,
        "channel_title": acct_map.get(j.account_id, j.account_id),
        "title": (j.metadata_snapshot_json or {}).get("title", ""),
        "status": j.status,
        "progress_pct": j.progress_pct,
        "bytes_uploaded": j.bytes_uploaded,
        "total_bytes": j.total_bytes,
        "upload_speed_bps": j.upload_speed_bps,
        "eta_seconds": j.eta_seconds,
        "youtube_video_id": j.youtube_video_id,
        "youtube_url": j.youtube_url,
        "scheduled_publish_at": j.scheduled_publish_at,
        "retry_count": j.retry_count,
        "max_retries": j.max_retries,
        "error_code": j.error_code,
        "error_message": j.error_message,
        "dry_run": j.dry_run,
        "verified_at": j.verified_at,
        "created_at": j.created_at,
        "started_at": j.started_at,
        "completed_at": j.completed_at,
    }


@router.get("/queue")
def list_upload_queue(db: Session = Depends(get_db)):
    jobs = db.query(UploadJob).order_by(UploadJob.created_at.desc()).limit(300).all()
    acct_map = {a.id: a.channel_title for a in db.query(YouTubeAccount).all()}
    vid_map = {v.id: v.filename for v in db.query(Video).all()}
    return {
        "jobs": [_serialize_job(j, acct_map, vid_map) for j in jobs],
        "throttling": get_throttle_config(db),
    }


@router.get("/history")
def list_upload_history(
    account_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(UploadHistory)
    if account_id:
        q = q.filter(UploadHistory.account_id == account_id)
    rows = q.order_by(UploadHistory.created_at.desc()).limit(300).all()
    acct_map = {a.id: a.channel_title for a in db.query(YouTubeAccount).all()}
    return {
        "history": [
            {
                "id": h.id,
                "job_id": h.job_id,
                "video_id": h.video_id,
                "account_id": h.account_id,
                "channel_title": acct_map.get(h.account_id, h.account_id),
                "youtube_video_id": h.youtube_video_id,
                "youtube_url": h.youtube_url,
                "status": h.status,
                "title": h.title,
                "privacy_status": h.privacy_status,
                "published_at": h.published_at,
                "verified": h.verified,
                "details": h.details_json,
                "created_at": h.created_at,
            }
            for h in rows
        ]
    }


@router.post("/enqueue")
def enqueue_bulk_uploads(payload: BulkUploadCreateIn, db: Session = Depends(get_db)):
    created: list[str] = []
    skipped: list[dict[str, str]] = []

    for vid_id in payload.video_ids:
        vid = db.get(Video, vid_id)
        if not vid:
            skipped.append({"video_id": vid_id, "reason": "Video not found"})
            continue
        for acct_id in payload.account_ids:
            acct = db.get(YouTubeAccount, acct_id)
            if not acct:
                skipped.append({"video_id": vid_id, "account_id": acct_id, "reason": "Account not found"})
                continue
            try:
                job = create_upload_job(
                    db,
                    video=vid,
                    account=acct,
                    dry_run=payload.dry_run,
                    scheduled_publish_at=payload.scheduled_publish_at,
                    allow_duplicate_job=payload.allow_duplicate_job,
                )
                created.append(job.id)
            except ValueError as exc:
                skipped.append({"video_id": vid_id, "account_id": acct_id, "reason": str(exc)})

    if created:
        supervisor.wake_uploads()
    return {"created_job_ids": created, "skipped": skipped}


@router.post("/{job_id}/pause")
def pause_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(UploadJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status in ("upload_pending", "uploading"):
        job.status = "paused"
        db.commit()
    return {"ok": True, "status": job.status}


@router.post("/{job_id}/resume")
def resume_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(UploadJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status == "paused":
        job.status = "upload_pending"
        db.commit()
        supervisor.wake_uploads()
    return {"ok": True, "status": job.status}


@router.post("/{job_id}/retry")
def retry_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(UploadJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status in ("failed", "cancelled", "paused"):
        job.status = "upload_pending"
        job.retry_count = 0
        job.next_retry_at = None
        job.error_code = None
        job.error_message = None
        db.commit()
        supervisor.wake_uploads()
    return {"ok": True, "status": job.status}


@router.post("/{job_id}/cancel")
def cancel_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(UploadJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status in ("upload_pending", "uploading", "paused"):
        job.status = "cancelled"
        db.commit()
    return {"ok": True, "status": job.status}


@router.post("/{job_id}/verify")
def manual_verify_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(UploadJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if not job.youtube_video_id:
        raise HTTPException(status_code=400, detail="Job has no YouTube video ID yet.")
    if job.dry_run:
        return {"ok": True, "status": job.status, "youtube_url": job.youtube_url, "dry_run": True}
    acct = db.get(YouTubeAccount, job.account_id)
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found.")
    yt = get_youtube_client(db, acct)
    updated = verify_uploaded_video(db, job, yt, on_public_callback=on_video_became_public)
    return {"ok": True, "status": updated.status, "youtube_url": updated.youtube_url}
