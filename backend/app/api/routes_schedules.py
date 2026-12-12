from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import require_studio_auth
from app.database.session import get_db
from app.models.entities import Schedule, Video, YouTubeAccount
from app.schemas.models import (
    BulkAutoScheduleIn,
    ChannelRuleUpdateIn,
    ScheduleCreateIn,
    ScheduleMoveIn,
)
from app.services.scheduler.smart_scheduler import (
    auto_assign_bulk_schedules,
    detect_schedule_conflict,
    get_or_create_channel_rule,
    schedule_video_for_channel,
    to_utc,
)
from app.workers.manager import supervisor

router = APIRouter(prefix="/api/schedules", tags=["schedules"], dependencies=[Depends(require_studio_auth)])


@router.get("")
def list_schedules(db: Session = Depends(get_db)):
    accounts = db.query(YouTubeAccount).all()
    rules = [get_or_create_channel_rule(db, a.id) for a in accounts]
    items = (
        db.query(Schedule)
        .filter(Schedule.is_channel_rule.is_(False))
        .order_by(Schedule.scheduled_at_utc.asc())
        .all()
    )
    acct_map = {a.id: a.channel_title for a in accounts}
    vid_map = {v.id: v.filename for v in db.query(Video).all()}
    return {
        "channel_rules": [
            {
                "id": r.id,
                "account_id": r.account_id,
                "channel_title": acct_map.get(r.account_id, r.account_id),
                "timezone": r.timezone,
                "daily_limit": r.daily_limit,
                "posting_times": r.posting_times_json or [],
            }
            for r in rules
        ],
        "schedules": [
            {
                "id": s.id,
                "account_id": s.account_id,
                "channel_title": acct_map.get(s.account_id, s.account_id),
                "video_id": s.video_id,
                "video_filename": vid_map.get(s.video_id or "", ""),
                "upload_job_id": s.upload_job_id,
                "timezone": s.timezone,
                "scheduled_at_utc": s.scheduled_at_utc,
                "status": s.status,
            }
            for s in items
        ],
    }


@router.put("/rules/{account_id}")
def update_channel_rule(account_id: str, payload: ChannelRuleUpdateIn, db: Session = Depends(get_db)):
    if not db.get(YouTubeAccount, account_id):
        raise HTTPException(status_code=404, detail="YouTube account not found.")
    rule = get_or_create_channel_rule(db, account_id)
    rule.timezone = payload.timezone
    rule.daily_limit = payload.daily_limit
    rule.posting_times_json = payload.posting_times
    db.commit()
    return {"ok": True}


@router.post("")
def create_schedule(payload: ScheduleCreateIn, db: Session = Depends(get_db)):
    video = db.get(Video, payload.video_id)
    account = db.get(YouTubeAccount, payload.account_id)
    if not video or not account:
        raise HTTPException(status_code=404, detail="Video or YouTube account not found.")
    try:
        utc_dt = to_utc(payload.scheduled_at_local, payload.timezone)
        sched = schedule_video_for_channel(
            db, video, account, utc_dt, tz_name=payload.timezone, dry_run=payload.dry_run
        )
        supervisor.wake_uploads()
        return {"id": sched.id, "scheduled_at_utc": sched.scheduled_at_utc, "upload_job_id": sched.upload_job_id}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/auto-assign")
def bulk_auto_schedule(payload: BulkAutoScheduleIn, db: Session = Depends(get_db)):
    try:
        created = auto_assign_bulk_schedules(
            db,
            video_ids=payload.video_ids,
            account_id=payload.account_id,
            start_date_local=payload.start_date_local,
            dry_run=payload.dry_run,
        )
        if created:
            supervisor.wake_uploads()
        return {"scheduled_count": len(created), "schedule_ids": [s.id for s in created]}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/{schedule_id}")
def move_schedule(schedule_id: str, payload: ScheduleMoveIn, db: Session = Depends(get_db)):
    sched = db.get(Schedule, schedule_id)
    if not sched or sched.is_channel_rule:
        raise HTTPException(status_code=404, detail="Schedule entry not found.")
    conflict = detect_schedule_conflict(
        db, sched.account_id, payload.scheduled_at_utc, exclude_schedule_id=sched.id
    )
    if conflict:
        raise HTTPException(status_code=409, detail="Schedule conflict near target timestamp.")
    sched.scheduled_at_utc = payload.scheduled_at_utc
    if sched.upload_job_id:
        from app.models.entities import UploadJob
        job = db.get(UploadJob, sched.upload_job_id)
        if job and job.status == "upload_pending":
            job.scheduled_publish_at = payload.scheduled_at_utc
            snap = dict(job.metadata_snapshot_json or {})
            snap["publish_at"] = payload.scheduled_at_utc.isoformat()
            job.metadata_snapshot_json = snap
    db.commit()
    return {"ok": True, "scheduled_at_utc": sched.scheduled_at_utc}


@router.delete("/{schedule_id}")
def delete_schedule(schedule_id: str, db: Session = Depends(get_db)):
    sched = db.get(Schedule, schedule_id)
    if not sched or sched.is_channel_rule:
        raise HTTPException(status_code=404, detail="Schedule entry not found.")
    sched.status = "cancelled"
    db.commit()
    return {"ok": True}
