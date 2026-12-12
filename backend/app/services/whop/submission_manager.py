from __future__ import annotations

import logging
import subprocess
import sys
import webbrowser
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import (
    Campaign,
    CampaignAccount,
    RewardSubmission,
    UploadJob,
    Video,
    VideoCampaignAssignment,
    YouTubeAccount,
)
from app.services.audit import record_audit
from app.services.notifications.notifier import create_notification
from app.services.whop.client import WhopAPIError, WhopClient, get_whop_token

logger = logging.getLogger("studio.whop.submissions")


def sync_whop_campaigns(db: Session) -> dict[str, Any]:
    """Fetch accessible Bounties / Content Rewards campaigns from Whop API v1 and upsert locally."""
    client = WhopClient()
    bounties = client.list_bounties(limit=50)
    synced = 0
    for b in bounties:
        ext_id = b.get("id")
        if not ext_id:
            continue
        camp = db.query(Campaign).filter(Campaign.external_campaign_id == ext_id).first()
        title = b.get("title") or b.get("name") or ext_id
        desc = b.get("description") or ""
        rate = str(b.get("gross_reward_amount") or b.get("reward_rate") or "")
        status_raw = (b.get("status") or "active").lower()
        mapped_status = "active" if status_raw in ("active", "open", "published") else status_raw
        deadline = None
        if b.get("expires_at") or b.get("deadline_at"):
            try:
                deadline = datetime.fromisoformat(str(b.get("expires_at") or b.get("deadline_at")).replace("Z", "+00:00"))
            except ValueError:
                pass

        if camp:
            camp.name = title
            camp.requirements_text = desc
            if rate:
                camp.reward_rate = rate
            camp.status = mapped_status
            camp.deadline_utc = deadline or camp.deadline_utc
            camp.metadata_json = b
        else:
            camp = Campaign(
                external_campaign_id=ext_id,
                name=title,
                source="whop_api",
                platform="youtube",
                reward_rate=rate,
                requirements_text=desc,
                submission_url=b.get("url") or f"https://whop.com/content-rewards/{ext_id}",
                deadline_utc=deadline,
                status=mapped_status,
                metadata_json=b,
            )
            db.add(camp)
        synced += 1
    db.commit()
    return {"synced_count": synced}


def _copy_to_clipboard_windows(text: str) -> bool:
    if sys.platform != "win32" or not text:
        return False
    try:
        subprocess.run(["clip"], input=text.encode("utf-8"), check=True, timeout=5)
        return True
    except Exception:
        return False


def _validate_submission_eligibility(
    db: Session,
    job: UploadJob,
    campaign: Campaign,
    account: YouTubeAccount,
) -> tuple[bool, str | None, str]:
    """Check publication, expiration, campaign account verification, and duplicate rules."""
    if job.status != "publicly_published" or not job.youtube_video_id or not job.youtube_url:
        return False, "Video is not publicly published with a verified YouTube URL yet.", "waiting_for_publication"

    if job.dry_run or job.youtube_video_id.startswith("dryrun_"):
        return False, "Dry-run upload cannot be submitted to a live Content Rewards campaign.", "manual_action_required"

    now = datetime.now(timezone.utc)
    if campaign.status == "expired":
        return False, f"Campaign '{campaign.name}' is expired.", "expired"
    if campaign.deadline_utc:
        dl = campaign.deadline_utc if campaign.deadline_utc.tzinfo else campaign.deadline_utc.replace(tzinfo=timezone.utc)
        if dl < now:
            campaign.status = "expired"
            return False, f"Campaign '{campaign.name}' deadline passed.", "expired"
    if campaign.status != "active":
        return False, f"Campaign '{campaign.name}' is '{campaign.status}', not active.", "manual_action_required"

    if campaign.platform and campaign.platform.lower() not in ("youtube", "youtube_shorts", "all"):
        return False, f"Campaign '{campaign.name}' targets '{campaign.platform}', not YouTube.", "manual_action_required"

    link = (
        db.query(CampaignAccount)
        .filter(CampaignAccount.campaign_id == campaign.id, CampaignAccount.account_id == account.id)
        .first()
    )
    if not link or not (link.is_connected and link.is_verified):
        return (
            False,
            f"Channel '{account.channel_title}' is not marked connected & verified for campaign '{campaign.name}'.",
            "manual_action_required",
        )

    dup = (
        db.query(RewardSubmission)
        .filter(
            RewardSubmission.campaign_id == campaign.id,
            RewardSubmission.youtube_video_id == job.youtube_video_id,
            RewardSubmission.status.in_(["submitted", "pending_review", "approved"]),
        )
        .first()
    )
    if dup:
        return False, f"Duplicate submission prevented: {job.youtube_video_id} already submitted to '{campaign.name}'.", "submitted"

    return True, None, "waiting_for_submission"


def execute_reward_submission(db: Session, sub: RewardSubmission) -> RewardSubmission:
    """Attempt authorized Whop API v1 submission, or mark clearly for browser-assisted confirmation."""
    campaign = db.get(Campaign, sub.campaign_id)
    job = db.get(UploadJob, sub.upload_job_id)
    account = db.get(YouTubeAccount, sub.account_id)
    video = db.get(Video, sub.video_id)
    if not campaign or not job or not account or not video:
        sub.status = "failed"
        sub.rejection_reason = "Missing campaign, upload job, account, or video."
        db.commit()
        return sub

    if sub.status in ("submitted", "pending_review", "approved"):
        return sub

    eligible, reason, target_status = _validate_submission_eligibility(db, job, campaign, account)
    if not eligible:
        sub.status = target_status
        sub.rejection_reason = reason
        if target_status == "expired":
            create_notification(
                db,
                category="content_rewards",
                severity="warning",
                title="Campaign Expired",
                message=reason or f"Campaign '{campaign.name}' expired.",
                action_url="/content-rewards",
                related_entity_type="reward_submission",
                related_entity_id=sub.id,
            )
        elif target_status == "manual_action_required":
            create_notification(
                db,
                category="content_rewards",
                severity="urgent",
                title="Content Rewards Action Required",
                message=f"{reason} Video URL: {job.youtube_url}",
                action_url=campaign.submission_url or "/content-rewards",
                related_entity_type="reward_submission",
                related_entity_id=sub.id,
            )
        db.commit()
        return sub

    token = get_whop_token()
    if not campaign.external_campaign_id or not token or not campaign.auto_submit_enabled:
        sub.submission_method = "browser_assisted"
        sub.status = "submission_required"
        sub.rejection_reason = (
            "Whop user token or external bounty ID not configured for unattended API submission; "
            "use Browser-Assisted Submission."
        )
        create_notification(
            db,
            category="content_rewards",
            severity="urgent",
            title=f"URGENT: Submit to {campaign.name} within {campaign.max_submit_window_minutes}m",
            message=f"Video '{job.metadata_snapshot_json.get('title', video.filename)}' is public ({job.youtube_url}). Open Content Rewards to submit.",
            action_url=campaign.submission_url or "/content-rewards",
            related_entity_type="reward_submission",
            related_entity_id=sub.id,
        )
        db.commit()
        return sub

    sub.status = "submitting"
    sub.submission_method = "whop_api"
    db.commit()

    client = WhopClient(token=token)
    title = job.metadata_snapshot_json.get("title") or video.filename
    try:
        attempt = client.create_submission_attempt(campaign.external_campaign_id)
        ext_sub_id = attempt.get("id")
        if not ext_sub_id:
            raise WhopAPIError("Whop API did not return a submission ID (btys_...).", retryable=False)

        submitted = client.submit_submission_deliverable(
            submission_id=ext_sub_id,
            youtube_url=job.youtube_url,
            caption=title,
        )
        sub.external_submission_id = ext_sub_id
        sub.submitted_at = datetime.now(timezone.utc)
        sub.response_json = submitted
        remote_status = str(submitted.get("status", "pending_review")).lower()
        sub.status = "approved" if remote_status == "approved" else ("pending_review" if "review" in remote_status else "submitted")
        sub.rejection_reason = None

        record_audit(
            db,
            action="whop_submission_succeeded",
            entity_type="reward_submission",
            entity_id=sub.id,
            details={"campaign_id": campaign.id, "external_submission_id": ext_sub_id, "youtube_url": job.youtube_url},
        )
        create_notification(
            db,
            category="content_rewards",
            severity="success",
            title="Content Rewards Submitted",
            message=f"Submitted {job.youtube_url} to '{campaign.name}' (ID: {ext_sub_id}).",
            action_url="/submission-history",
            related_entity_type="reward_submission",
            related_entity_id=sub.id,
        )
        db.commit()
        return sub

    except WhopAPIError as exc:
        sub.retry_count += 1
        sub.rejection_reason = str(exc)
        if exc.status_code in (401, 403):
            sub.status = "manual_action_required"
            sub.submission_method = "browser_assisted"
        elif exc.retryable and sub.retry_count < 3:
            sub.status = "waiting_for_submission"
        else:
            sub.status = "failed"

        create_notification(
            db,
            category="content_rewards",
            severity="urgent",
            title=f"URGENT: Whop Submission Needs Attention ({campaign.name})",
            message=f"{exc} | Video URL: {job.youtube_url}",
            action_url=campaign.submission_url or "/content-rewards",
            related_entity_type="reward_submission",
            related_entity_id=sub.id,
        )
        db.commit()
        return sub


def on_video_became_public(db: Session, job: UploadJob) -> list[RewardSubmission]:
    """Immediately queue & attempt Content Rewards submissions when a video becomes public."""
    if job.status != "publicly_published" or not job.youtube_video_id or not job.youtube_url:
        return []

    assignments = (
        db.query(VideoCampaignAssignment)
        .filter(
            VideoCampaignAssignment.video_id == job.video_id,
            VideoCampaignAssignment.account_id == job.account_id,
        )
        .all()
    )
    created_or_updated: list[RewardSubmission] = []
    now = datetime.now(timezone.utc)

    for assign in assignments:
        campaign = db.get(Campaign, assign.campaign_id)
        if not campaign:
            continue

        existing = (
            db.query(RewardSubmission)
            .filter(
                RewardSubmission.upload_job_id == job.id,
                RewardSubmission.campaign_id == campaign.id,
            )
            .first()
        )
        if existing and existing.status in ("submitted", "pending_review", "approved"):
            continue

        if not existing:
            existing = RewardSubmission(
                upload_job_id=job.id,
                video_id=job.video_id,
                account_id=job.account_id,
                campaign_id=campaign.id,
                youtube_video_id=job.youtube_video_id,
                youtube_url=job.youtube_url,
                status="waiting_for_submission",
                public_detected_at=now,
                deadline_at=now + timedelta(minutes=campaign.max_submit_window_minutes or 30),
            )
            db.add(existing)
            db.flush()
        else:
            existing.youtube_video_id = job.youtube_video_id
            existing.youtube_url = job.youtube_url
            existing.public_detected_at = existing.public_detected_at or now
            existing.deadline_at = existing.deadline_at or (now + timedelta(minutes=campaign.max_submit_window_minutes or 30))

        db.commit()
        result = execute_reward_submission(db, existing)
        created_or_updated.append(result)

    return created_or_updated


def launch_browser_assisted_submission(db: Session, sub: RewardSubmission) -> dict[str, Any]:
    """Open campaign submission page in user's browser and copy verified YouTube URL to clipboard."""
    campaign = db.get(Campaign, sub.campaign_id)
    if not campaign:
        raise ValueError("Campaign not found.")
    if not sub.youtube_url:
        raise ValueError("No verified YouTube URL available yet.")

    copied = _copy_to_clipboard_windows(sub.youtube_url)
    target_url = campaign.submission_url or (
        f"https://whop.com/content-rewards/{campaign.external_campaign_id}"
        if campaign.external_campaign_id
        else "https://whop.com"
    )
    opened = False
    try:
        opened = webbrowser.open(target_url)
    except Exception:
        pass

    sub.submission_method = "browser_assisted"
    if sub.status in ("waiting_for_submission", "manual_action_required", "failed"):
        sub.status = "submission_required"
    db.commit()

    return {
        "submission_id": sub.id,
        "campaign_name": campaign.name,
        "target_url": target_url,
        "youtube_url": sub.youtube_url,
        "copied_to_clipboard": copied,
        "browser_opened": opened,
        "requires_user_confirmation": True,
    }


def confirm_submission_completed(
    db: Session,
    sub: RewardSubmission,
    external_submission_id: str | None = None,
    notes: str | None = None,
) -> RewardSubmission:
    """Explicit user confirmation after browser-assisted or manual submission on Whop."""
    if not sub.youtube_url:
        raise ValueError("Cannot confirm submission without a verified YouTube URL.")
    sub.status = "submitted"
    sub.submitted_at = datetime.now(timezone.utc)
    if external_submission_id:
        sub.external_submission_id = external_submission_id.strip()
    sub.rejection_reason = None
    sub.response_json = {"confirmed_by_user": True, "notes": notes or ""}
    record_audit(
        db,
        action="whop_submission_confirmed",
        entity_type="reward_submission",
        entity_id=sub.id,
        details={"external_submission_id": sub.external_submission_id, "youtube_url": sub.youtube_url},
    )
    create_notification(
        db,
        category="content_rewards",
        severity="success",
        title="Content Rewards Submission Confirmed",
        message=f"Confirmed submission for {sub.youtube_url}.",
        related_entity_type="reward_submission",
        related_entity_id=sub.id,
        trigger_desktop=False,
    )
    db.commit()
    db.refresh(sub)
    return sub


def sync_submission_statuses(db: Session) -> int:
    """Poll Whop API v1 for status updates on submitted/pending_review entries."""
    token = get_whop_token()
    if not token:
        return 0
    client = WhopClient(token=token)
    subs = (
        db.query(RewardSubmission)
        .filter(
            RewardSubmission.submission_method == "whop_api",
            RewardSubmission.external_submission_id.is_not(None),
            RewardSubmission.status.in_(["submitted", "pending_review"]),
        )
        .all()
    )
    updated = 0
    for sub in subs:
        try:
            data = client.get_submission(sub.external_submission_id)
            remote_status = str(data.get("status", "")).lower()
            if remote_status == "approved":
                sub.status = "approved"
                updated += 1
            elif remote_status in ("rejected", "denied"):
                sub.status = "rejected"
                sub.rejection_reason = data.get("rejection_reason") or data.get("feedback") or "Rejected by reviewer"
                updated += 1
            elif "review" in remote_status:
                sub.status = "pending_review"
            sub.response_json = data
        except Exception:
            pass
    if updated:
        db.commit()
    return updated
