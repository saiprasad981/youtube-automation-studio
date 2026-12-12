from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import require_studio_auth
from app.database.session import get_db
from app.models.entities import (
    Campaign,
    CampaignAccount,
    RewardSubmission,
    Video,
    VideoCampaignAssignment,
    YouTubeAccount,
)
from app.schemas.models import (
    AssignCampaignVideosIn,
    CampaignAccountLinkIn,
    CampaignCreateIn,
    ConfirmSubmissionIn,
    WhopConfigIn,
)
from app.services.whop.client import WhopAPIError, get_whop_token, save_whop_token
from app.services.whop.submission_manager import (
    confirm_submission_completed,
    execute_reward_submission,
    launch_browser_assisted_submission,
    sync_whop_campaigns,
)

router = APIRouter(prefix="/api/rewards", tags=["content_rewards"], dependencies=[Depends(require_studio_auth)])


@router.get("/config")
def get_whop_config():
    tok = get_whop_token()
    return {"whop_connected": bool(tok)}


@router.post("/config")
def set_whop_config(payload: WhopConfigIn):
    save_whop_token(payload.api_token)
    return {"whop_connected": bool(get_whop_token())}


@router.post("/campaigns/sync")
def sync_campaigns(db: Session = Depends(get_db)):
    try:
        return sync_whop_campaigns(db)
    except WhopAPIError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/campaigns")
def list_campaigns(db: Session = Depends(get_db)):
    campaigns = db.query(Campaign).order_by(Campaign.created_at.desc()).all()
    links = db.query(CampaignAccount).all()
    acct_map = {a.id: a.channel_title for a in db.query(YouTubeAccount).all()}
    links_by_camp: dict[str, list[dict]] = {}
    for l in links:
        links_by_camp.setdefault(l.campaign_id, []).append(
            {
                "id": l.id,
                "account_id": l.account_id,
                "channel_title": acct_map.get(l.account_id, l.account_id),
                "is_connected": l.is_connected,
                "is_verified": l.is_verified,
                "eligibility_status": l.eligibility_status,
                "notes": l.notes,
            }
        )
    return {
        "campaigns": [
            {
                "id": c.id,
                "external_campaign_id": c.external_campaign_id,
                "name": c.name,
                "source": c.source,
                "platform": c.platform,
                "reward_rate": c.reward_rate,
                "requirements_text": c.requirements_text,
                "submission_url": c.submission_url,
                "deadline_utc": c.deadline_utc,
                "status": c.status,
                "auto_submit_enabled": c.auto_submit_enabled,
                "max_submit_window_minutes": c.max_submit_window_minutes,
                "connected_accounts": links_by_camp.get(c.id, []),
                "created_at": c.created_at,
            }
            for c in campaigns
        ]
    }


@router.post("/campaigns")
def create_campaign(payload: CampaignCreateIn, db: Session = Depends(get_db)):
    c = Campaign(
        external_campaign_id=payload.external_campaign_id or None,
        name=payload.name.strip(),
        source="whop_api" if payload.external_campaign_id else "manual",
        platform=payload.platform,
        reward_rate=payload.reward_rate,
        requirements_text=payload.requirements_text,
        submission_url=payload.submission_url,
        deadline_utc=payload.deadline_utc,
        status=payload.status,
        auto_submit_enabled=payload.auto_submit_enabled,
        max_submit_window_minutes=payload.max_submit_window_minutes,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id, "name": c.name}


@router.put("/campaigns/{campaign_id}")
def update_campaign(campaign_id: str, payload: CampaignCreateIn, db: Session = Depends(get_db)):
    c = db.get(Campaign, campaign_id)
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    c.external_campaign_id = payload.external_campaign_id or None
    c.name = payload.name.strip()
    c.platform = payload.platform
    c.reward_rate = payload.reward_rate
    c.requirements_text = payload.requirements_text
    c.submission_url = payload.submission_url
    c.deadline_utc = payload.deadline_utc
    c.status = payload.status
    c.auto_submit_enabled = payload.auto_submit_enabled
    c.max_submit_window_minutes = payload.max_submit_window_minutes
    db.commit()
    return {"ok": True}


@router.delete("/campaigns/{campaign_id}")
def delete_campaign(campaign_id: str, db: Session = Depends(get_db)):
    c = db.get(Campaign, campaign_id)
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    db.delete(c)
    db.commit()
    return {"ok": True}


@router.post("/campaigns/{campaign_id}/accounts")
def link_campaign_account(campaign_id: str, payload: CampaignAccountLinkIn, db: Session = Depends(get_db)):
    if not db.get(Campaign, campaign_id) or not db.get(YouTubeAccount, payload.account_id):
        raise HTTPException(status_code=404, detail="Campaign or YouTube account not found.")
    link = (
        db.query(CampaignAccount)
        .filter(CampaignAccount.campaign_id == campaign_id, CampaignAccount.account_id == payload.account_id)
        .first()
    )
    if link:
        link.is_connected = payload.is_connected
        link.is_verified = payload.is_verified
        link.eligibility_status = payload.eligibility_status
        link.notes = payload.notes
    else:
        link = CampaignAccount(
            campaign_id=campaign_id,
            account_id=payload.account_id,
            is_connected=payload.is_connected,
            is_verified=payload.is_verified,
            eligibility_status=payload.eligibility_status,
            notes=payload.notes,
        )
        db.add(link)
    db.commit()
    return {"ok": True}


@router.post("/assign")
def assign_videos_to_campaign(payload: AssignCampaignVideosIn, db: Session = Depends(get_db)):
    if not db.get(Campaign, payload.campaign_id):
        raise HTTPException(status_code=404, detail="Campaign not found.")
    created = 0
    for vid_id in payload.video_ids:
        if not db.get(Video, vid_id):
            continue
        for acct_id in payload.account_ids:
            if not db.get(YouTubeAccount, acct_id):
                continue
            exists = (
                db.query(VideoCampaignAssignment)
                .filter(
                    VideoCampaignAssignment.video_id == vid_id,
                    VideoCampaignAssignment.account_id == acct_id,
                    VideoCampaignAssignment.campaign_id == payload.campaign_id,
                )
                .first()
            )
            if not exists:
                db.add(
                    VideoCampaignAssignment(
                        video_id=vid_id, account_id=acct_id, campaign_id=payload.campaign_id
                    )
                )
                created += 1
    db.commit()
    return {"assigned_count": created}


@router.get("/submissions")
def list_submissions(db: Session = Depends(get_db)):
    subs = db.query(RewardSubmission).order_by(RewardSubmission.created_at.desc()).limit(300).all()
    acct_map = {a.id: a.channel_title for a in db.query(YouTubeAccount).all()}
    camp_map = {c.id: c.name for c in db.query(Campaign).all()}
    vid_map = {v.id: v.filename for v in db.query(Video).all()}
    return {
        "submissions": [
            {
                "id": s.id,
                "upload_job_id": s.upload_job_id,
                "video_id": s.video_id,
                "video_filename": vid_map.get(s.video_id, s.video_id),
                "account_id": s.account_id,
                "channel_title": acct_map.get(s.account_id, s.account_id),
                "campaign_id": s.campaign_id,
                "campaign_name": camp_map.get(s.campaign_id, s.campaign_id),
                "youtube_video_id": s.youtube_video_id,
                "youtube_url": s.youtube_url,
                "external_submission_id": s.external_submission_id,
                "submission_method": s.submission_method,
                "status": s.status,
                "public_detected_at": s.public_detected_at,
                "deadline_at": s.deadline_at,
                "submitted_at": s.submitted_at,
                "rejection_reason": s.rejection_reason,
                "retry_count": s.retry_count,
                "created_at": s.created_at,
            }
            for s in subs
        ]
    }


@router.post("/submissions/{submission_id}/submit-now")
def submit_now(submission_id: str, db: Session = Depends(get_db)):
    sub = db.get(RewardSubmission, submission_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Submission record not found.")
    updated = execute_reward_submission(db, sub)
    return {"id": updated.id, "status": updated.status, "rejection_reason": updated.rejection_reason}


@router.post("/submissions/{submission_id}/browser-assist")
def browser_assist(submission_id: str, db: Session = Depends(get_db)):
    sub = db.get(RewardSubmission, submission_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Submission record not found.")
    try:
        return launch_browser_assisted_submission(db, sub)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/submissions/{submission_id}/confirm")
def confirm_submission(submission_id: str, payload: ConfirmSubmissionIn, db: Session = Depends(get_db)):
    sub = db.get(RewardSubmission, submission_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Submission record not found.")
    try:
        updated = confirm_submission_completed(
            db, sub, external_submission_id=payload.external_submission_id, notes=payload.notes
        )
        return {"id": updated.id, "status": updated.status, "submitted_at": updated.submitted_at}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
