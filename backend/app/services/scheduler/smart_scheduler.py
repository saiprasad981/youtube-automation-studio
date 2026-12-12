from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import Schedule, UploadJob, Video, VideoMetadata, YouTubeAccount
from app.services.notifications.notifier import create_notification
from app.services.oauth.google_oauth import get_youtube_client
from app.services.youtube.uploader import create_upload_job, verify_uploaded_video


def to_utc(dt_str: str, tz_name: str = "Asia/Kolkata") -> datetime:
    dt = datetime.fromisoformat(dt_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(tz_name))
    return dt.astimezone(timezone.utc)


def get_or_create_channel_rule(db: Session, account_id: str) -> Schedule:
    rule = (
        db.query(Schedule)
        .filter(Schedule.account_id == account_id, Schedule.is_channel_rule.is_(True))
        .first()
    )
    if not rule:
        rule = Schedule(
            account_id=account_id,
            timezone=settings.default_timezone,
            daily_limit=2,
            posting_times_json=["10:00", "18:00"],
            status="configured",
            is_channel_rule=True,
        )
        db.add(rule)
        db.commit()
        db.refresh(rule)
    return rule


def detect_schedule_conflict(
    db: Session,
    account_id: str,
    scheduled_at_utc: datetime,
    window_minutes: int = 30,
    exclude_schedule_id: str | None = None,
) -> Schedule | None:
    start = scheduled_at_utc - timedelta(minutes=window_minutes)
    end = scheduled_at_utc + timedelta(minutes=window_minutes)
    q = db.query(Schedule).filter(
        Schedule.account_id == account_id,
        Schedule.is_channel_rule.is_(False),
        Schedule.status.in_(["pending", "triggered"]),
        Schedule.scheduled_at_utc >= start,
        Schedule.scheduled_at_utc <= end,
    )
    if exclude_schedule_id:
        q = q.filter(Schedule.id != exclude_schedule_id)
    return q.first()


def schedule_video_for_channel(
    db: Session,
    video: Video,
    account: YouTubeAccount,
    scheduled_at_utc: datetime,
    tz_name: str = "Asia/Kolkata",
    dry_run: bool = False,
    create_job_now: bool = True,
) -> Schedule:
    if scheduled_at_utc.tzinfo is None:
        scheduled_at_utc = scheduled_at_utc.replace(tzinfo=timezone.utc)

    conflict = detect_schedule_conflict(db, account.id, scheduled_at_utc)
    if conflict:
        raise ValueError(
            f"Schedule conflict on '{account.channel_title}' near {scheduled_at_utc.isoformat()}."
        )

    # Update or create account-specific metadata so publishAt and privacyStatus=private are aligned
    meta = (
        db.query(VideoMetadata)
        .filter(VideoMetadata.video_id == video.id, VideoMetadata.account_id == account.id)
        .first()
    )
    if not meta:
        base = (
            db.query(VideoMetadata)
            .filter(VideoMetadata.video_id == video.id, VideoMetadata.account_id.is_(None))
            .first()
        )
        meta = VideoMetadata(
            video_id=video.id,
            account_id=account.id,
            title=base.title if base else video.filename,
            description=base.description if base else "",
            tags_json=list(base.tags_json) if base else [],
            category_id=base.category_id if base else "22",
            default_language=base.default_language if base else "en",
            default_audio_language=base.default_audio_language if base else "en",
            thumbnail_path=base.thumbnail_path if base else video.thumbnail_path,
        )
        db.add(meta)

    meta.privacy_status = "private"
    meta.publish_at = scheduled_at_utc
    meta.timezone = tz_name
    db.flush()

    upload_job = None
    if create_job_now:
        upload_job = create_upload_job(
            db,
            video=video,
            account=account,
            dry_run=dry_run,
            scheduled_publish_at=scheduled_at_utc,
        )

    sched = Schedule(
        account_id=account.id,
        video_id=video.id,
        upload_job_id=upload_job.id if upload_job else None,
        timezone=tz_name,
        scheduled_at_utc=scheduled_at_utc,
        status="pending",
        is_channel_rule=False,
    )
    db.add(sched)
    db.commit()
    db.refresh(sched)
    return sched


def auto_assign_bulk_schedules(
    db: Session,
    video_ids: list[str],
    account_id: str,
    start_date_local: str | None = None,
    dry_run: bool = False,
) -> list[Schedule]:
    """Assign slots across days respecting the channel's daily_limit and posting_times_json."""
    account = db.get(YouTubeAccount, account_id)
    if not account:
        raise ValueError("YouTube account not found.")

    rule = get_or_create_channel_rule(db, account_id)
    tz = ZoneInfo(rule.timezone or settings.default_timezone)
    times = sorted(rule.posting_times_json or ["10:00", "18:00"])
    daily_cap = max(1, min(rule.daily_limit or len(times), len(times)))

    now_local = datetime.now(tz)
    if start_date_local:
        day_cursor = datetime.fromisoformat(start_date_local).replace(tzinfo=tz)
    else:
        day_cursor = now_local

    created: list[Schedule] = []
    idx = 0
    safety_days = 0
    while idx < len(video_ids) and safety_days < 365:
        for t_str in times[:daily_cap]:
            if idx >= len(video_ids):
                break
            hh, mm = [int(x) for x in t_str.split(":", 1)]
            slot_local = day_cursor.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if slot_local <= now_local + timedelta(minutes=15):
                continue
            slot_utc = slot_local.astimezone(timezone.utc)
            if detect_schedule_conflict(db, account_id, slot_utc, window_minutes=15):
                continue
            video = db.get(Video, video_ids[idx])
            if not video:
                idx += 1
                continue
            created.append(
                schedule_video_for_channel(
                    db, video, account, slot_utc, tz_name=rule.timezone, dry_run=dry_run
                )
            )
            idx += 1
        day_cursor = day_cursor + timedelta(days=1)
        safety_days += 1

    return created


def check_scheduled_publications(
    db: Session,
    on_public_callback=None,
) -> list[str]:
    """Check scheduled upload jobs whose publishAt has passed and verify live status via YouTube API."""
    now = datetime.now(timezone.utc)
    due_jobs = (
        db.query(UploadJob)
        .filter(
            UploadJob.status == "scheduled",
            UploadJob.scheduled_publish_at.is_not(None),
            UploadJob.scheduled_publish_at <= now,
        )
        .all()
    )
    newly_public: list[str] = []
    for job in due_jobs:
        if job.dry_run:
            job.status = "publicly_published"
            job.verified_at = now
            db.commit()
            newly_public.append(job.id)
            if on_public_callback:
                on_public_callback(db, job)
            continue

        account = db.get(YouTubeAccount, job.account_id)
        if not account:
            continue
        try:
            yt = get_youtube_client(db, account)
            updated = verify_uploaded_video(db, job, yt, on_public_callback=on_public_callback)
            if updated.status == "publicly_published":
                newly_public.append(updated.id)
                sched = db.query(Schedule).filter(Schedule.upload_job_id == updated.id).first()
                if sched:
                    sched.status = "published"
                create_notification(
                    db,
                    category="schedule",
                    severity="success",
                    title="Scheduled Video Now Public",
                    message=f"'{updated.metadata_snapshot_json.get('title', 'Video')}' is now public on '{account.channel_title}'.",
                    action_url="/content-rewards",
                    related_entity_type="upload_job",
                    related_entity_id=updated.id,
                )
                db.commit()
        except Exception:
            pass
    return newly_public
