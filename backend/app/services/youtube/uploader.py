from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    ApplicationSetting,
    UploadHistory,
    UploadJob,
    Video,
    VideoMetadata,
    YouTubeAccount,
)
from app.services.audit import record_audit
from app.services.notifications.notifier import create_notification
from app.services.oauth.google_oauth import get_youtube_client
from app.services.video.thumbnail import validate_thumbnail_file

logger = logging.getLogger("studio.youtube.uploader")


def get_throttle_config(db: Session) -> dict[str, int]:
    row = db.get(ApplicationSetting, "upload_throttling")
    cfg = {
        "max_concurrent_uploads": settings.max_concurrent_uploads,
        "upload_delay_seconds": settings.upload_delay_seconds,
        "max_uploads_per_hour": settings.max_uploads_per_hour,
        "default_daily_upload_limit": settings.default_daily_upload_limit,
    }
    if row and isinstance(row.value_json, dict):
        cfg.update(row.value_json)
    return cfg


def build_metadata_snapshot(meta: VideoMetadata | None, video: Video) -> dict[str, Any]:
    if not meta:
        return {
            "title": Path(video.filename).stem[:100],
            "description": "",
            "tags": [],
            "category_id": "22",
            "default_language": "en",
            "default_audio_language": "en",
            "privacy_status": "private",
            "publish_at": None,
            "timezone": settings.default_timezone,
            "made_for_kids": False,
            "age_restricted": False,
            "playlist_id": None,
            "license": "youtube",
            "embeddable": True,
            "comment_status": "allow_all",
            "paid_product_placement": False,
            "contains_synthetic_media": False,
            "recording_date": None,
            "recording_location": None,
            "thumbnail_path": video.thumbnail_path,
        }
    publish_at_iso = None
    if meta.publish_at:
        pa = meta.publish_at
        if pa.tzinfo is None:
            pa = pa.replace(tzinfo=timezone.utc)
        publish_at_iso = pa.astimezone(timezone.utc).isoformat()
    return {
        "title": (meta.title or Path(video.filename).stem)[:100],
        "description": meta.description or "",
        "tags": list(meta.tags_json or []),
        "category_id": meta.category_id or "22",
        "default_language": meta.default_language or "en",
        "default_audio_language": meta.default_audio_language or "en",
        "privacy_status": meta.privacy_status or "private",
        "publish_at": publish_at_iso,
        "timezone": meta.timezone or settings.default_timezone,
        "made_for_kids": bool(meta.made_for_kids),
        "age_restricted": bool(meta.age_restricted),
        "playlist_id": meta.playlist_id,
        "license": meta.license or "youtube",
        "embeddable": bool(meta.embeddable),
        "comment_status": meta.comment_status or "allow_all",
        "paid_product_placement": bool(meta.paid_product_placement),
        "contains_synthetic_media": bool(meta.contains_synthetic_media),
        "recording_date": meta.recording_date,
        "recording_location": meta.recording_location,
        "thumbnail_path": meta.thumbnail_path or video.thumbnail_path,
    }


def check_duplicate_upload_job(
    db: Session,
    video: Video,
    account_id: str,
    exclude_job_id: str | None = None,
) -> UploadJob | None:
    """Prevent uploading the same checksum to the same channel twice."""
    q = db.query(UploadJob).filter(
        UploadJob.account_id == account_id,
        UploadJob.file_checksum == video.checksum_sha256,
        UploadJob.status.in_(
            [
                "upload_pending",
                "uploading",
                "processing",
                "uploaded_private",
                "scheduled",
                "publicly_published",
            ]
        ),
    )
    if exclude_job_id:
        q = q.filter(UploadJob.id != exclude_job_id)
    return q.first()


def create_upload_job(
    db: Session,
    video: Video,
    account: YouTubeAccount,
    dry_run: bool = False,
    scheduled_publish_at: datetime | None = None,
    allow_duplicate_job: bool = False,
) -> UploadJob:
    if not allow_duplicate_job:
        existing = check_duplicate_upload_job(db, video, account.id)
        if existing:
            raise ValueError(
                f"Duplicate upload prevented: '{video.filename}' already has job {existing.id} ({existing.status}) on '{account.channel_title}'."
            )

    meta = (
        db.query(VideoMetadata)
        .filter(VideoMetadata.video_id == video.id, VideoMetadata.account_id == account.id)
        .first()
    ) or (
        db.query(VideoMetadata)
        .filter(VideoMetadata.video_id == video.id, VideoMetadata.account_id.is_(None))
        .first()
    )
    snapshot = build_metadata_snapshot(meta, video)
    if scheduled_publish_at:
        pa = scheduled_publish_at
        if pa.tzinfo is None:
            pa = pa.replace(tzinfo=timezone.utc)
        snapshot["privacy_status"] = "private"
        snapshot["publish_at"] = pa.astimezone(timezone.utc).isoformat()
    elif snapshot.get("publish_at"):
        scheduled_publish_at = datetime.fromisoformat(snapshot["publish_at"])
        snapshot["privacy_status"] = "private"

    job = UploadJob(
        video_id=video.id,
        account_id=account.id,
        file_checksum=video.checksum_sha256,
        metadata_snapshot_json=snapshot,
        status="upload_pending",
        total_bytes=video.file_size or 0,
        scheduled_publish_at=scheduled_publish_at,
        dry_run=dry_run,
    )
    db.add(job)
    db.flush()
    record_audit(
        db,
        action="upload_job_created",
        entity_type="upload_job",
        entity_id=job.id,
        details={"video_id": video.id, "account_id": account.id, "dry_run": dry_run},
    )
    db.commit()
    db.refresh(job)
    return job


def _build_youtube_insert_body(snapshot: dict[str, Any]) -> tuple[dict[str, Any], str]:
    privacy = snapshot.get("privacy_status", "private")
    publish_at = snapshot.get("publish_at")
    if publish_at:
        # Official YouTube API requirement: scheduled videos MUST be private with publishAt
        privacy = "private"

    snippet: dict[str, Any] = {
        "title": (snapshot.get("title") or "Untitled Video")[:100],
        "description": snapshot.get("description") or "",
        "categoryId": str(snapshot.get("category_id") or "22"),
        "defaultLanguage": snapshot.get("default_language") or "en",
        "defaultAudioLanguage": snapshot.get("default_audio_language") or "en",
    }
    tags = [t.strip() for t in (snapshot.get("tags") or []) if t and t.strip()]
    if tags:
        snippet["tags"] = tags[:30]

    status: dict[str, Any] = {
        "privacyStatus": privacy,
        "selfDeclaredMadeForKids": bool(snapshot.get("made_for_kids", False)),
        "license": snapshot.get("license") or "youtube",
        "embeddable": bool(snapshot.get("embeddable", True)),
        "containsSyntheticMedia": bool(snapshot.get("contains_synthetic_media", False)),
    }
    if publish_at:
        dt = datetime.fromisoformat(publish_at)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        status["publishAt"] = dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    body: dict[str, Any] = {"snippet": snippet, "status": status}
    parts = ["snippet", "status"]

    rec_date = snapshot.get("recording_date")
    rec_loc = snapshot.get("recording_location")
    if rec_date or rec_loc:
        rec_details: dict[str, Any] = {}
        if rec_date:
            rec_details["recordingDate"] = rec_date if "T" in rec_date else f"{rec_date}T00:00:00Z"
        if isinstance(rec_loc, dict) and rec_loc.get("latitude") is not None:
            rec_details["location"] = rec_loc
        if rec_details:
            body["recordingDetails"] = rec_details
            parts.append("recordingDetails")

    if snapshot.get("paid_product_placement"):
        body["paidProductPlacementDetails"] = {"hasPaidProductPlacement": True}
        parts.append("paidProductPlacementDetails")

    return body, ",".join(parts)


def verify_uploaded_video(
    db: Session,
    job: UploadJob,
    yt_client: Any,
    on_public_callback: Callable[[Session, UploadJob], None] | None = None,
) -> UploadJob:
    """Verify uploaded video existence, channel ownership, metadata, and publication state via YouTube API."""
    if not job.youtube_video_id:
        raise ValueError("Cannot verify upload without youtube_video_id.")

    account = db.get(YouTubeAccount, job.account_id)
    resp = yt_client.videos().list(part="snippet,status,processingDetails", id=job.youtube_video_id).execute()
    items = resp.get("items", [])
    if not items:
        raise ValueError(f"YouTube verification failed: video {job.youtube_video_id} not found via API.")

    item = items[0]
    snippet = item.get("snippet", {})
    status = item.get("status", {})
    processing = item.get("processingDetails", {})

    if account and snippet.get("channelId") != account.channel_id:
        raise ValueError(
            f"Channel mismatch during verification: expected {account.channel_id}, got {snippet.get('channelId')}."
        )

    privacy = status.get("privacyStatus", "private")
    publish_at = status.get("publishAt")
    proc_status = processing.get("processingStatus")

    if privacy == "public":
        job.status = "publicly_published"
    elif privacy == "private" and publish_at:
        job.status = "scheduled"
    elif proc_status == "processing":
        job.status = "processing"
    else:
        job.status = "uploaded_private"

    job.youtube_url = f"https://www.youtube.com/watch?v={job.youtube_video_id}"
    job.verified_at = datetime.now(timezone.utc)
    if not job.completed_at:
        job.completed_at = datetime.now(timezone.utc)

    # Record immutable upload history snapshot
    existing_hist = db.query(UploadHistory).filter(UploadHistory.job_id == job.id).first()
    if existing_hist:
        existing_hist.status = job.status
        existing_hist.privacy_status = privacy
        existing_hist.verified = True
        existing_hist.youtube_url = job.youtube_url
        existing_hist.details_json = {"snippet": snippet, "status": status, "processing": processing}
    else:
        db.add(
            UploadHistory(
                job_id=job.id,
                video_id=job.video_id,
                account_id=job.account_id,
                youtube_video_id=job.youtube_video_id,
                youtube_url=job.youtube_url,
                status=job.status,
                title=snippet.get("title", ""),
                privacy_status=privacy,
                published_at=datetime.now(timezone.utc) if privacy == "public" else None,
                verified=True,
                details_json={"snippet": snippet, "status": status, "processing": processing},
            )
        )

    db.commit()
    db.refresh(job)

    if job.status == "publicly_published" and on_public_callback:
        on_public_callback(db, job)

    return job


def _check_channel_and_hourly_limits(db: Session, account: YouTubeAccount) -> None:
    cfg = get_throttle_config(db)
    now = datetime.now(timezone.utc)
    hour_ago = now - timedelta(hours=1)
    day_ago = now - timedelta(hours=24)

    hourly_count = (
        db.query(UploadJob)
        .filter(
            UploadJob.started_at >= hour_ago,
            UploadJob.status.in_(["uploading", "processing", "uploaded_private", "scheduled", "publicly_published"]),
            UploadJob.dry_run.is_(False),
        )
        .count()
    )
    if hourly_count >= cfg["max_uploads_per_hour"]:
        raise RuntimeError(f"HOURLY_THROTTLE: Reached max {cfg['max_uploads_per_hour']} uploads/hour.")

    acct_daily = (
        db.query(UploadJob)
        .filter(
            UploadJob.account_id == account.id,
            UploadJob.started_at >= day_ago,
            UploadJob.status.in_(["uploading", "processing", "uploaded_private", "scheduled", "publicly_published"]),
            UploadJob.dry_run.is_(False),
        )
        .count()
    )
    limit = account.daily_upload_limit or cfg["default_daily_upload_limit"]
    if acct_daily >= limit:
        raise RuntimeError(f"CHANNEL_DAILY_LIMIT: Channel '{account.channel_title}' reached daily limit ({limit}).")


def execute_upload_job(
    db: Session,
    job: UploadJob,
    on_public_callback: Callable[[Session, UploadJob], None] | None = None,
) -> UploadJob:
    """Execute a single upload job with duplicate checks, resumable upload, thumbnail/playlist, and verification."""
    video = db.get(Video, job.video_id)
    account = db.get(YouTubeAccount, job.account_id)
    if not video or not account:
        job.status = "failed"
        job.error_code = "MISSING_ENTITY"
        job.error_message = "Associated video or YouTube account no longer exists."
        db.commit()
        return job

    # Duplicate / already-uploaded check before starting
    if job.youtube_video_id and not job.dry_run:
        logger.info("Job %s already has youtube_video_id %s; verifying instead of re-uploading.", job.id, job.youtube_video_id)
        yt = get_youtube_client(db, account)
        return verify_uploaded_video(db, job, yt, on_public_callback=on_public_callback)

    dup = check_duplicate_upload_job(db, video, account.id, exclude_job_id=job.id)
    if dup and dup.youtube_video_id:
        job.status = "failed"
        job.error_code = "DUPLICATE_PREVENTED"
        job.error_message = f"Prevented duplicate upload; already uploaded as {dup.youtube_video_id}."
        db.commit()
        return job

    file_path = Path(video.file_path)
    if not file_path.exists():
        job.status = "failed"
        job.error_code = "FILE_NOT_FOUND"
        job.error_message = f"Local video file missing: {file_path}"
        db.commit()
        return job

    snapshot = dict(job.metadata_snapshot_json or {})
    job.started_at = datetime.now(timezone.utc)
    job.status = "uploading"
    job.total_bytes = file_path.stat().st_size
    job.error_code = None
    job.error_message = None
    db.commit()

    create_notification(
        db,
        category="upload",
        severity="info",
        title="Upload Started",
        message=f"Uploading '{snapshot.get('title', video.filename)}' to '{account.channel_title}'"
        + (" (Dry Run)" if job.dry_run else ""),
        related_entity_type="upload_job",
        related_entity_id=job.id,
        trigger_desktop=False,
    )
    db.commit()

    if job.dry_run:
        # Safe dry-run simulation that does not upload to YouTube or publish anything live
        for pct in (25.0, 50.0, 75.0, 100.0):
            db.refresh(job)
            if job.status in ("paused", "cancelled"):
                return job
            job.progress_pct = pct
            job.bytes_uploaded = int((pct / 100.0) * job.total_bytes)
            job.upload_speed_bps = 15_000_000.0
            job.eta_seconds = 0.0 if pct == 100.0 else 1.0
            db.commit()
            time.sleep(0.05)

        fake_id = f"dryrun_{job.id[:8]}"
        job.youtube_video_id = fake_id
        job.youtube_url = f"https://www.youtube.com/watch?v={fake_id}"
        job.verified_at = datetime.now(timezone.utc)
        job.completed_at = datetime.now(timezone.utc)
        if snapshot.get("publish_at"):
            job.status = "scheduled"
        elif snapshot.get("privacy_status") == "public":
            job.status = "publicly_published"
        else:
            job.status = "uploaded_private"

        db.add(
            UploadHistory(
                job_id=job.id,
                video_id=job.video_id,
                account_id=job.account_id,
                youtube_video_id=fake_id,
                youtube_url=job.youtube_url,
                status=job.status,
                title=snapshot.get("title", video.filename),
                privacy_status=snapshot.get("privacy_status", "private"),
                verified=True,
                details_json={"dry_run": True, "snapshot": snapshot},
            )
        )
        create_notification(
            db,
            category="upload",
            severity="success",
            title="Dry-Run Upload Completed",
            message=f"Simulated upload for '{snapshot.get('title', video.filename)}' ({job.status}).",
            related_entity_type="upload_job",
            related_entity_id=job.id,
            trigger_desktop=False,
        )
        db.commit()
        if job.status == "publicly_published" and on_public_callback:
            on_public_callback(db, job)
        return job

    try:
        _check_channel_and_hourly_limits(db, account)
        yt = get_youtube_client(db, account)
        body, parts = _build_youtube_insert_body(snapshot)
        media = MediaFileUpload(str(file_path), chunksize=8 * 1024 * 1024, resumable=True)
        request = yt.videos().insert(part=parts, body=body, media_body=media)

        t0 = time.monotonic()
        response = None
        while response is None:
            db.refresh(job)
            if job.status == "paused":
                return job
            if job.status == "cancelled":
                return job

            status_chunk, response = request.next_chunk()
            if hasattr(request, "resumable_uri") and request.resumable_uri and not job.resumable_session_uri:
                job.resumable_session_uri = request.resumable_uri
            if status_chunk:
                prog = round(status_chunk.progress() * 100.0, 2)
                uploaded = int(status_chunk.resumable_progress)
                elapsed = max(time.monotonic() - t0, 0.1)
                speed = uploaded / elapsed
                remaining = max(job.total_bytes - uploaded, 0)
                eta = (remaining / speed) if speed > 0 else None
                job.progress_pct = prog
                job.bytes_uploaded = uploaded
                job.upload_speed_bps = round(speed, 2)
                job.eta_seconds = round(eta, 1) if eta is not None else None
                db.commit()

        job.progress_pct = 100.0
        job.bytes_uploaded = job.total_bytes
        job.eta_seconds = 0.0
        job.youtube_video_id = response["id"]
        job.status = "processing"
        db.commit()

        # Upload custom thumbnail if configured & valid
        thumb_path_str = snapshot.get("thumbnail_path")
        if thumb_path_str and Path(thumb_path_str).exists():
            tpath = Path(thumb_path_str)
            val = validate_thumbnail_file(tpath)
            if val["valid"]:
                yt.thumbnails().set(
                    videoId=job.youtube_video_id,
                    media_body=MediaFileUpload(str(tpath)),
                ).execute()
            else:
                logger.warning("Skipping invalid thumbnail for %s: %s", job.id, val["errors"])

        # Add to playlist if configured
        playlist_id = snapshot.get("playlist_id")
        if playlist_id:
            try:
                yt.playlistItems().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "playlistId": playlist_id,
                            "resourceId": {"kind": "youtube#video", "videoId": job.youtube_video_id},
                        }
                    },
                ).execute()
            except Exception as pl_exc:
                logger.warning("Playlist assignment warning for %s: %s", job.youtube_video_id, pl_exc)

        # Mandatory post-upload verification
        verified_job = verify_uploaded_video(db, job, yt, on_public_callback=on_public_callback)
        create_notification(
            db,
            category="upload",
            severity="success",
            title="Upload Verified",
            message=f"'{snapshot.get('title', video.filename)}' verified on '{account.channel_title}' ({verified_job.status}).",
            action_url="/upload-history",
            related_entity_type="upload_job",
            related_entity_id=verified_job.id,
        )
        db.commit()
        return verified_job

    except HttpError as exc:
        code = exc.resp.status if exc.resp else 500
        msg = str(exc)
        is_quota = code == 403 and "quotaExceeded" in msg
        retryable = code in (429, 500, 502, 503, 504)
        job.error_code = "YOUTUBE_QUOTA_EXCEEDED" if is_quota else f"HTTP_{code}"
        job.error_message = msg[:1000]
        if retryable and job.retry_count < job.max_retries:
            job.retry_count += 1
            delay = min(60 * (2 ** (job.retry_count - 1)), 1800)
            job.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
            job.status = "upload_pending"
        else:
            job.status = "failed"
            create_notification(
                db,
                category="upload",
                severity="error",
                title="YouTube Upload Failed",
                message=f"Failed uploading '{snapshot.get('title', video.filename)}': {job.error_code}",
                action_url="/upload-queue",
                related_entity_type="upload_job",
                related_entity_id=job.id,
            )
        db.commit()
        return job

    except Exception as exc:
        msg = str(exc)
        if msg.startswith(("HOURLY_THROTTLE:", "CHANNEL_DAILY_LIMIT:")):
            job.status = "upload_pending"
            job.next_retry_at = datetime.now(timezone.utc) + timedelta(minutes=15)
            job.error_code = msg.split(":", 1)[0]
            job.error_message = msg
            create_notification(
                db,
                category="quota",
                severity="warning",
                title="Upload Throttled / Limit Reached",
                message=msg,
                related_entity_type="upload_job",
                related_entity_id=job.id,
            )
        else:
            job.error_code = "UPLOAD_ERROR"
            job.error_message = msg[:1000]
            if job.retry_count < job.max_retries:
                job.retry_count += 1
                job.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=30 * job.retry_count)
                job.status = "upload_pending"
            else:
                job.status = "failed"
                create_notification(
                    db,
                    category="upload",
                    severity="error",
                    title="Upload Failed",
                    message=f"Upload error for '{snapshot.get('title', video.filename)}': {msg[:200]}",
                    related_entity_type="upload_job",
                    related_entity_id=job.id,
                )
        db.commit()
        return job
