from __future__ import annotations

import logging
import queue
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.database.session import SessionLocal
from app.models.entities import (
    AIProvider,
    Notification,
    RewardSubmission,
    UploadJob,
    Video,
    YouTubeAccount,
)
from app.services.ai.metadata_generator import generate_video_metadata
from app.services.notifications.notifier import create_notification
from app.services.oauth.google_oauth import get_account_credentials, get_youtube_client
from app.services.scheduler.smart_scheduler import check_scheduled_publications
from app.services.video.scanner import extract_preview_thumbnail
from app.services.whop.submission_manager import (
    execute_reward_submission,
    on_video_became_public,
    sync_submission_statuses,
)
from app.services.youtube.uploader import (
    execute_upload_job,
    get_throttle_config,
    verify_uploaded_video,
)

logger = logging.getLogger("studio.workers")


class WorkerSupervisor:
    """Manages 10 independent daemon threads with graceful shutdown and crash recovery."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._threads: dict[str, threading.Thread] = {}
        self._status: dict[str, dict[str, Any]] = {}
        self.metadata_task_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self.scan_task_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self._urgent_whop_event = threading.Event()
        self._upload_wake_event = threading.Event()

    def wake_uploads(self) -> None:
        self._upload_wake_event.set()

    def wake_whop(self) -> None:
        self._urgent_whop_event.set()

    def enqueue_metadata_generation(self, task: dict[str, Any]) -> None:
        self.metadata_task_queue.put(task)

    def recover_interrupted_jobs(self) -> dict[str, int]:
        """Recover interrupted jobs on startup without duplicating uploads or submissions."""
        recovered_uploads = 0
        recovered_submissions = 0
        db = SessionLocal()
        try:
            in_flight = db.query(UploadJob).filter(UploadJob.status == "uploading").all()
            for job in in_flight:
                if job.youtube_video_id:
                    job.status = "processing"
                else:
                    job.status = "upload_pending"
                recovered_uploads += 1

            stuck_subs = db.query(RewardSubmission).filter(RewardSubmission.status == "submitting").all()
            for sub in stuck_subs:
                sub.status = "waiting_for_submission"
                recovered_submissions += 1

            if recovered_uploads or recovered_submissions:
                create_notification(
                    db,
                    category="system",
                    severity="info",
                    title="Crash/Restart Job Recovery",
                    message=(
                        f"Recovered {recovered_uploads} interrupted upload job(s) and "
                        f"{recovered_submissions} reward submission(s) safely."
                    ),
                    trigger_desktop=False,
                )
            db.commit()
        finally:
            db.close()
        return {
            "recovered_uploads": recovered_uploads,
            "recovered_submissions": recovered_submissions,
        }

    def start(self) -> None:
        self._stop_event.clear()
        self.recover_interrupted_jobs()

        workers = {
            "video_scanning": self._worker_video_scanning,
            "metadata_generation": self._worker_metadata_generation,
            "thumbnail_processing": self._worker_thumbnail_processing,
            "youtube_uploads": self._worker_youtube_uploads,
            "scheduled_publishing": self._worker_scheduled_publishing,
            "publication_verification": self._worker_publication_verification,
            "content_rewards_submission": self._worker_content_rewards,
            "oauth_token_refresh": self._worker_oauth_refresh,
            "ai_provider_health": self._worker_ai_health,
            "notifications_deadline": self._worker_notifications,
        }
        for name, fn in workers.items():
            self._status[name] = {"running": True, "last_tick": None, "last_error": None}
            t = threading.Thread(target=self._run_loop, args=(name, fn), name=f"worker-{name}", daemon=True)
            self._threads[name] = t
            t.start()
        logger.info("Started %d independent background workers.", len(workers))

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        self._upload_wake_event.set()
        self._urgent_whop_event.set()
        for name, t in self._threads.items():
            t.join(timeout=timeout)
            if name in self._status:
                self._status[name]["running"] = False
        self._threads.clear()
        logger.info("Stopped all background workers.")

    def get_health(self) -> dict[str, dict[str, Any]]:
        return {
            name: {**info, "alive": bool(self._threads.get(name) and self._threads[name].is_alive())}
            for name, info in self._status.items()
        }

    def _run_loop(self, name: str, fn) -> None:
        while not self._stop_event.is_set():
            try:
                sleep_seconds = fn()
                self._status[name]["last_tick"] = datetime.now(timezone.utc).isoformat()
                self._status[name]["last_error"] = None
            except Exception as exc:
                self._status[name]["last_error"] = str(exc)
                logger.exception("Worker %s error: %s", name, exc)
                sleep_seconds = 10.0
            self._stop_event.wait(timeout=max(0.5, float(sleep_seconds or 5.0)))

    def _worker_video_scanning(self) -> float:
        try:
            task = self.scan_task_queue.get_nowait()
        except queue.Empty:
            return 3.0
        from app.services.video.scanner import scan_folder
        db = SessionLocal()
        try:
            scan_folder(
                db,
                task["folder_path"],
                recursive=task.get("recursive", True),
                allow_duplicates=task.get("allow_duplicates", False),
            )
        finally:
            db.close()
        return 0.5

    def _worker_metadata_generation(self) -> float:
        try:
            task = self.metadata_task_queue.get_nowait()
        except queue.Empty:
            return 2.0
        db = SessionLocal()
        try:
            video = db.get(Video, task["video_id"])
            if video:
                generate_video_metadata(
                    db,
                    video,
                    analyze_video_content=task.get("analyze_video_content", False),
                    writing_style=task.get("writing_style", "informative"),
                    custom_instructions=task.get("custom_instructions", ""),
                    account_id=task.get("account_id"),
                )
        finally:
            db.close()
        return 0.5

    def _worker_thumbnail_processing(self) -> float:
        db = SessionLocal()
        try:
            videos = db.query(Video).filter(Video.thumbnail_path.is_(None)).limit(5).all()
            for vid in videos:
                p = Path(vid.file_path)
                if p.exists():
                    thumb = extract_preview_thumbnail(p, vid.id, vid.duration_seconds)
                    if thumb:
                        vid.thumbnail_path = str(thumb)
            if videos:
                db.commit()
        finally:
            db.close()
        return 15.0

    def _worker_youtube_uploads(self) -> float:
        self._upload_wake_event.clear()
        db = SessionLocal()
        try:
            cfg = get_throttle_config(db)
            now = datetime.now(timezone.utc)
            active_count = db.query(UploadJob).filter(UploadJob.status == "uploading").count()
            if active_count >= max(1, cfg["max_concurrent_uploads"]):
                return 3.0

            pending = (
                db.query(UploadJob)
                .filter(UploadJob.status == "upload_pending")
                .order_by(UploadJob.created_at.asc())
                .all()
            )
            chosen: UploadJob | None = None
            for job in pending:
                if job.next_retry_at:
                    nr = job.next_retry_at if job.next_retry_at.tzinfo else job.next_retry_at.replace(tzinfo=timezone.utc)
                    if nr > now:
                        continue
                acct = db.get(YouTubeAccount, job.account_id)
                if not acct or acct.status in ("disconnected", "revoked"):
                    continue
                chosen = job
                break

            if not chosen:
                self._upload_wake_event.wait(timeout=4.0)
                return 0.5

            result = execute_upload_job(db, chosen, on_public_callback=on_video_became_public)
            if result.status == "publicly_published":
                self.wake_whop()
            delay = 0.5 if result.dry_run else float(cfg.get("upload_delay_seconds", 15))
            return delay
        finally:
            db.close()

    def _worker_scheduled_publishing(self) -> float:
        db = SessionLocal()
        try:
            newly_public = check_scheduled_publications(db, on_public_callback=on_video_became_public)
            if newly_public:
                self.wake_whop()
        finally:
            db.close()
        return 30.0

    def _worker_publication_verification(self) -> float:
        db = SessionLocal()
        try:
            processing = (
                db.query(UploadJob)
                .filter(
                    UploadJob.status == "processing",
                    UploadJob.youtube_video_id.is_not(None),
                    UploadJob.dry_run.is_(False),
                )
                .limit(10)
                .all()
            )
            for job in processing:
                acct = db.get(YouTubeAccount, job.account_id)
                if not acct or acct.status != "connected":
                    continue
                try:
                    yt = get_youtube_client(db, acct)
                    updated = verify_uploaded_video(db, job, yt, on_public_callback=on_video_became_public)
                    if updated.status == "publicly_published":
                        self.wake_whop()
                except Exception:
                    pass
        finally:
            db.close()
        return 20.0

    def _worker_content_rewards(self) -> float:
        self._urgent_whop_event.clear()
        db = SessionLocal()
        try:
            # First ensure any publicly_published jobs with assignments have submissions queued
            waiting_subs = (
                db.query(RewardSubmission)
                .filter(RewardSubmission.status == "waiting_for_submission")
                .order_by(RewardSubmission.deadline_at.asc())
                .all()
            )
            for sub in waiting_subs:
                execute_reward_submission(db, sub)

            sync_submission_statuses(db)
        finally:
            db.close()
        self._urgent_whop_event.wait(timeout=8.0)
        return 0.5

    def _worker_oauth_refresh(self) -> float:
        db = SessionLocal()
        try:
            threshold = datetime.now(timezone.utc) + timedelta(minutes=15)
            accounts = (
                db.query(YouTubeAccount)
                .filter(YouTubeAccount.status == "connected")
                .all()
            )
            for acct in accounts:
                exp = acct.token_expires_at
                if exp:
                    if exp.tzinfo is None:
                        exp = exp.replace(tzinfo=timezone.utc)
                    if exp <= threshold:
                        try:
                            get_account_credentials(db, acct)
                        except Exception:
                            pass
        finally:
            db.close()
        return 120.0

    def _worker_ai_health(self) -> float:
        db = SessionLocal()
        try:
            now = datetime.now(timezone.utc)
            providers = (
                db.query(AIProvider)
                .filter(AIProvider.rate_limit_reset_at.is_not(None))
                .all()
            )
            changed = False
            for p in providers:
                rt = p.rate_limit_reset_at if p.rate_limit_reset_at.tzinfo else p.rate_limit_reset_at.replace(tzinfo=timezone.utc)
                if rt <= now:
                    p.rate_limit_reset_at = None
                    changed = True
            if changed:
                db.commit()
        finally:
            db.close()
        return 30.0

    def _worker_notifications(self) -> float:
        db = SessionLocal()
        try:
            now = datetime.now(timezone.utc)
            urgent_window = now + timedelta(minutes=10)
            due_subs = (
                db.query(RewardSubmission)
                .filter(
                    RewardSubmission.status.in_(["waiting_for_submission", "submission_required", "manual_action_required"]),
                    RewardSubmission.deadline_at.is_not(None),
                    RewardSubmission.deadline_at <= urgent_window,
                    RewardSubmission.deadline_at >= now,
                )
                .all()
            )
            for sub in due_subs:
                already_alerted = (
                    db.query(Notification)
                    .filter(
                        Notification.related_entity_id == sub.id,
                        Notification.category == "content_rewards_deadline",
                    )
                    .first()
                )
                if not already_alerted:
                    mins = max(1, int((sub.deadline_at.replace(tzinfo=timezone.utc) - now).total_seconds() // 60))
                    create_notification(
                        db,
                        category="content_rewards_deadline",
                        severity="urgent",
                        title=f"DEADLINE ALERT: {mins}m left to submit!",
                        message=f"Content Rewards submission for {sub.youtube_url} expires in ~{mins} minutes!",
                        action_url="/content-rewards",
                        related_entity_type="reward_submission",
                        related_entity_id=sub.id,
                    )
            db.commit()
        finally:
            db.close()
        return 30.0


supervisor = WorkerSupervisor()
