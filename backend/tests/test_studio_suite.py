from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.logging_config import redact_secrets
from app.models.entities import (
    AIProvider,
    Campaign,
    CampaignAccount,
    RewardSubmission,
    UploadJob,
    Video,
    VideoCampaignAssignment,
    VideoMetadata,
    YouTubeAccount,
)
from app.services.ai.metadata_generator import generate_video_metadata
from app.services.ai.router import AIProviderError, register_provider, route_and_execute
from app.services.oauth.google_oauth import disconnect_account, get_account_credentials
from app.services.scheduler.smart_scheduler import (
    auto_assign_bulk_schedules,
    check_scheduled_publications,
    get_or_create_channel_rule,
    schedule_video_for_channel,
    to_utc,
)
from app.services.video.scanner import scan_folder
from app.services.video.thumbnail import optimize_thumbnail_for_youtube, validate_thumbnail_file
from app.services.whop.submission_manager import (
    confirm_submission_completed,
    execute_reward_submission,
    on_video_became_public,
)
from app.services.youtube.uploader import create_upload_job, execute_upload_job
from app.workers.manager import WorkerSupervisor


def _make_sample_mp4(path: Path, color: str = "blue") -> None:
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=c={color}:s=640x360:d=1",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, timeout=20)
    assert res.returncode == 0, res.stderr.decode("utf-8", errors="ignore")


def test_multi_account_separation_and_disconnect(isolated_env):
    db = isolated_env["db_factory"]()
    store = isolated_env["store"]

    cred_a = {
        "token": "tok_channel_a",
        "refresh_token": "ref_channel_a",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": "cid",
        "client_secret": "csec",
        "scopes": ["https://www.googleapis.com/auth/youtube.upload"],
        "expiry": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
    }
    cred_b = {
        "token": "tok_channel_b",
        "refresh_token": "ref_channel_b",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": "cid",
        "client_secret": "csec",
        "scopes": ["https://www.googleapis.com/auth/youtube.upload"],
        "expiry": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
    }

    acct_a = YouTubeAccount(
        channel_id="UC_CHANNEL_A",
        channel_title="Alpha Channel",
        channel_url="https://www.youtube.com/channel/UC_CHANNEL_A",
        encrypted_credentials=store.encrypt_json(cred_a),
        status="connected",
    )
    acct_b = YouTubeAccount(
        channel_id="UC_CHANNEL_B",
        channel_title="Beta Channel",
        channel_url="https://www.youtube.com/channel/UC_CHANNEL_B",
        encrypted_credentials=store.encrypt_json(cred_b),
        status="connected",
    )
    db.add_all([acct_a, acct_b])
    db.commit()

    got_a = get_account_credentials(db, acct_a)
    got_b = get_account_credentials(db, acct_b)
    assert got_a.token == "tok_channel_a"
    assert got_b.token == "tok_channel_b"
    assert got_a.refresh_token != got_b.refresh_token

    disconnect_account(db, acct_a, revoke_remote=False)
    assert acct_a.status == "disconnected"
    assert acct_a.encrypted_credentials == ""
    assert get_account_credentials(db, acct_b).token == "tok_channel_b"
    db.close()


def test_bulk_import_20_videos_and_duplicate_detection(isolated_env):
    db = isolated_env["db_factory"]()
    tmp = isolated_env["tmp_path"]
    batch_dir = tmp / "batch"
    sub_dir = batch_dir / "nested"
    sub_dir.mkdir(parents=True)

    # Create a master sample MP4 and copy it with unique byte suffixes or distinct durations?
    # Using unique metadata title tag via ffmpeg -c copy is instant!
    base_mp4 = tmp / "base.mp4"
    _make_sample_mp4(base_mp4, color="red")

    for i in range(20):
        target = (sub_dir if i >= 15 else batch_dir) / f"clip_{i:02d}.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(base_mp4), "-c", "copy", "-metadata", f"title=Clip {i}", str(target)],
            capture_output=True,
            check=True,
        )

    # Add an exact binary duplicate in nested folder
    dup_file = sub_dir / "clip_00_copy.mp4"
    dup_file.write_bytes((batch_dir / "clip_00.mp4").read_bytes())

    res = scan_folder(db, str(batch_dir), recursive=True, allow_duplicates=False)
    assert res["total_scanned"] == 21
    assert res["imported_count"] == 20
    assert res["duplicate_skipped_count"] == 1
    assert db.query(Video).count() == 20
    # Ensure original files remain untouched
    assert dup_file.exists()
    assert (batch_dir / "clip_00.mp4").exists()

    first_vid = db.query(Video).first()
    assert first_vid.video_codec == "h264"
    assert first_vid.width == 640 and first_vid.height == 360
    assert len(first_vid.checksum_sha256) == 64
    db.close()


def test_thumbnail_validation_and_optimization(isolated_env):
    tmp = isolated_env["tmp_path"]
    small_img = tmp / "small.png"
    Image.new("RGB", (320, 180), color=(20, 40, 80)).save(small_img, format="PNG")
    bad = validate_thumbnail_file(small_img)
    assert bad["valid"] is False
    assert any("640px" in e for e in bad["errors"])

    valid_img = tmp / "valid.jpg"
    Image.new("RGB", (1280, 720), color=(20, 40, 80)).save(valid_img, format="JPEG")
    ok = validate_thumbnail_file(valid_img)
    assert ok["valid"] is True
    assert ok["errors"] == []

    opt_img = tmp / "optimized.jpg"
    optimize_thumbnail_for_youtube(small_img, opt_img)
    assert opt_img.exists()


def test_ai_model_routing_fallback_and_secret_redaction(isolated_env, monkeypatch):
    db = isolated_env["db_factory"]()
    store = isolated_env["store"]

    prov1 = register_provider(db, "gemini", "Primary Gemini", "AIzaSyTestSecretKey1234567890", preferred_order=1)
    prov2 = register_provider(db, "openai", "Fallback OpenAI", "sk-TestOpenAISecretKey1234567890", preferred_order=2)

    assert "AIzaSyTestSecretKey1234567890" not in prov1.masked_key
    assert "sk-TestOpenAISecretKey1234567890" not in redact_secrets("Error with sk-TestOpenAISecretKey1234567890")
    assert store.get_secret(prov1.secret_ref) == "AIzaSyTestSecretKey1234567890"

    calls = []

    def fake_call_provider_model(provider_rec, model_identifier, prompt, system_prompt="", image_bytes_list=None, timeout_seconds=45.0):
        calls.append((provider_rec.provider, model_identifier))
        if provider_rec.provider == "gemini":
            raise AIProviderError("Rate limited", status_code=429, retryable=True, rate_limited=True)
        return {
            "text": json.dumps({
                "titles": ["Title 1", "Title 2", "Title 3", "Title 4", "Title 5"],
                "descriptions": ["Desc 1", "Desc 2", "Desc 3"],
                "tags": ["youtube", "shorts"],
                "hashtags": ["#Shorts"],
                "category_id": "28",
                "category_name": "Science & Technology",
                "thumbnail_text_suggestions": ["WATCH THIS"],
                "pinned_comment_suggestions": ["What do you think?"],
            }),
            "prompt_tokens": 120,
            "completion_tokens": 200,
            "latency_ms": 42.0,
        }

    monkeypatch.setattr("app.services.ai.router.call_provider_model", fake_call_provider_model)

    vid = Video(
        file_path=str(isolated_env["tmp_path"] / "ai_test.mp4"),
        filename="how_solar_panels_work.mp4",
        file_size=1024,
        checksum_sha256="a" * 64,
        duration_seconds=45.0,
        width=1920,
        height=1080,
        aspect_ratio="16:9",
    )
    db.add(vid)
    db.commit()

    result = generate_video_metadata(db, vid, analyze_video_content=False)
    assert result["model_used"]["provider"] == "openai"
    assert result["model_used"]["fallback_used"] is True
    assert len(result["suggestions"]["titles"]) == 5

    # Auth error (401) must NOT retry or loop endlessly on same key
    auth_calls = []

    def fake_auth_fail(provider_rec, model_identifier, **kwargs):
        auth_calls.append(provider_rec.id)
        raise AIProviderError("Invalid key", status_code=401, retryable=False, auth_error=True)

    monkeypatch.setattr("app.services.ai.router.call_provider_model", fake_auth_fail)
    with pytest.raises(AIProviderError):
        route_and_execute(db, "simple_title", "hello", max_attempts_per_model=3)
    # Only 1 attempt per remaining eligible model, no retries on 401
    assert len(auth_calls) <= 4
    db.close()


def test_upload_verification_duplicate_prevention_and_whop_submission(isolated_env, monkeypatch):
    db = isolated_env["db_factory"]()
    tmp = isolated_env["tmp_path"]
    store = isolated_env["store"]

    mp4_a = tmp / "channel_a_vid.mp4"
    mp4_b = tmp / "channel_b_vid.mp4"
    _make_sample_mp4(mp4_a, color="green")
    _make_sample_mp4(mp4_b, color="yellow")

    scan_res = scan_folder(db, str(tmp), recursive=False)
    assert scan_res["imported_count"] == 2
    vids = db.query(Video).order_by(Video.filename.asc()).all()
    vid_a, vid_b = vids[0], vids[1]

    acct_a = YouTubeAccount(
        channel_id="UC_A", channel_title="Channel A", channel_url="https://youtube.com/channel/UC_A",
        encrypted_credentials=store.encrypt_json({"token": "ta"}), status="connected",
    )
    acct_b = YouTubeAccount(
        channel_id="UC_B", channel_title="Channel B", channel_url="https://youtube.com/channel/UC_B",
        encrypted_credentials=store.encrypt_json({"token": "tb"}), status="connected",
    )
    db.add_all([acct_a, acct_b])
    db.commit()

    # Set video A to public and assign to an active Whop Content Rewards campaign
    meta_a = db.query(VideoMetadata).filter(VideoMetadata.video_id == vid_a.id).first()
    meta_a.title = "Real Public Clip"
    meta_a.privacy_status = "public"
    db.commit()

    camp = Campaign(
        external_campaign_id="bnty_live_123",
        name="Creator Clipping Campaign",
        source="whop_api",
        platform="youtube",
        reward_rate="$2 / 1k views",
        status="active",
        auto_submit_enabled=True,
        max_submit_window_minutes=30,
    )
    db.add(camp)
    db.flush()
    db.add(CampaignAccount(campaign_id=camp.id, account_id=acct_a.id, is_connected=True, is_verified=True, eligibility_status="eligible"))
    db.add(VideoCampaignAssignment(video_id=vid_a.id, account_id=acct_a.id, campaign_id=camp.id))
    db.commit()

    # Mock YouTube client for each channel independently
    def fake_yt_client(session, account):
        client = MagicMock()
        yt_id = f"yt_{account.channel_id}_999"
        insert_req = MagicMock()
        insert_req.resumable_uri = f"https://upload.example/{yt_id}"
        chunk_status = MagicMock()
        chunk_status.progress.return_value = 1.0
        chunk_status.resumable_progress = 1024
        insert_req.next_chunk.side_effect = [(chunk_status, {"id": yt_id})]
        client.videos.return_value.insert.return_value = insert_req
        client.videos.return_value.list.return_value.execute.return_value = {
            "items": [
                {
                    "id": yt_id,
                    "snippet": {"channelId": account.channel_id, "title": "Real Public Clip"},
                    "status": {"privacyStatus": "public"},
                    "processingDetails": {"processingStatus": "succeeded"},
                }
            ]
        }
        return client

    monkeypatch.setattr("app.services.youtube.uploader.get_youtube_client", fake_yt_client)

    # Mock Whop API v1 submission
    monkeypatch.setattr("app.services.whop.submission_manager.get_whop_token", lambda: "whop_user_tok_123")
    whop_calls = []

    class FakeWhopClient:
        def __init__(self, token=None):
            self.token = token

        def create_submission_attempt(self, bounty_id):
            whop_calls.append(("create", bounty_id))
            return {"id": "btys_attempt_001", "status": "in_progress"}

        def submit_submission_deliverable(self, submission_id, youtube_url, caption=""):
            whop_calls.append(("submit", submission_id, youtube_url))
            return {"id": submission_id, "status": "pending_review"}

    monkeypatch.setattr("app.services.whop.submission_manager.WhopClient", FakeWhopClient)

    job_a = create_upload_job(db, vid_a, acct_a, dry_run=False)
    job_b = create_upload_job(db, vid_b, acct_b, dry_run=False)

    # Duplicate upload job on same channel & checksum must be rejected
    with pytest.raises(ValueError, match="Duplicate upload prevented"):
        create_upload_job(db, vid_a, acct_a, dry_run=False)

    res_a = execute_upload_job(db, job_a, on_public_callback=on_video_became_public)
    res_b = execute_upload_job(db, job_b, on_public_callback=on_video_became_public)

    assert res_a.status == "publicly_published"
    assert res_a.youtube_url == "https://www.youtube.com/watch?v=yt_UC_A_999"
    assert res_b.status == "publicly_published"
    assert res_b.youtube_url == "https://www.youtube.com/watch?v=yt_UC_B_999"

    # Whop submission should have triggered immediately ONLY for assigned video A
    subs = db.query(RewardSubmission).all()
    assert len(subs) == 1
    assert subs[0].status == "pending_review"
    assert subs[0].external_submission_id == "btys_attempt_001"
    assert subs[0].youtube_url == "https://www.youtube.com/watch?v=yt_UC_A_999"
    assert len(whop_calls) == 2

    # Re-calling on_video_became_public must NOT double-submit
    on_video_became_public(db, res_a)
    assert len(whop_calls) == 2
    db.close()


def test_scheduling_and_crash_recovery(isolated_env, monkeypatch):
    db = isolated_env["db_factory"]()
    tmp = isolated_env["tmp_path"]
    mp4 = tmp / "sched.mp4"
    _make_sample_mp4(mp4)
    scan_folder(db, str(tmp), recursive=False)
    vid = db.query(Video).first()

    acct = YouTubeAccount(
        channel_id="UC_SCHED", channel_title="Sched Channel", channel_url="https://youtube.com/channel/UC_SCHED",
        encrypted_credentials="enc", status="connected",
    )
    db.add(acct)
    db.commit()

    utc_dt = to_utc("2026-12-20T18:30:00", "Asia/Kolkata")
    assert utc_dt.hour == 13 and utc_dt.minute == 0  # IST is UTC+5:30

    sched = schedule_video_for_channel(db, vid, acct, utc_dt, tz_name="Asia/Kolkata", dry_run=True)
    job = db.get(UploadJob, sched.upload_job_id)
    assert job.metadata_snapshot_json["privacy_status"] == "private"
    assert job.metadata_snapshot_json["publish_at"] is not None

    # Simulate crash while uploading: one job with youtube_video_id, one without
    job_with_id = UploadJob(
        video_id=vid.id, account_id=acct.id, file_checksum="x" * 64,
        status="uploading", youtube_video_id="yt_partial_1",
    )
    job_no_id = UploadJob(
        video_id=vid.id, account_id=acct.id, file_checksum="y" * 64,
        status="uploading", youtube_video_id=None,
    )
    db.add_all([job_with_id, job_no_id])
    db.commit()

    monkeypatch.setattr("app.workers.manager.SessionLocal", isolated_env["db_factory"])
    sup = WorkerSupervisor()
    rec = sup.recover_interrupted_jobs()
    assert rec["recovered_uploads"] == 2

    db.refresh(job_with_id)
    db.refresh(job_no_id)
    assert job_with_id.status == "processing"
    assert job_no_id.status == "upload_pending"
    db.close()


def test_fastapi_endpoints_end_to_end(isolated_env, monkeypatch):
    monkeypatch.setattr("app.database.session.SessionLocal", isolated_env["db_factory"])
    monkeypatch.setattr("app.api.deps.get_db", lambda: isolated_env["db_factory"]())

    def override_get_db():
        s = isolated_env["db_factory"]()
        try:
            yield s
        finally:
            s.close()

    from app.database.session import get_db
    from app.main import app

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    r_dash = client.get("/api/dashboard")
    assert r_dash.status_code == 200
    assert "summary" in r_dash.json()

    r_camp = client.post("/api/rewards/campaigns", json={
        "name": "Manual Campaign",
        "platform": "youtube",
        "reward_rate": "$1.5/1k",
        "submission_url": "https://whop.com/campaign/test",
    })
    assert r_camp.status_code == 200
    assert client.get("/api/rewards/campaigns").json()["campaigns"][0]["name"] == "Manual Campaign"

    app.dependency_overrides.clear()
