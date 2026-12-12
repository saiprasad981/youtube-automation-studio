from __future__ import annotations

from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class GoogleOAuthConfigIn(BaseModel):
    client_id: str
    client_secret: str
    redirect_uri: str | None = None


class WhopConfigIn(BaseModel):
    api_token: str


class FolderScanIn(BaseModel):
    folder_path: str
    recursive: bool = True
    allow_duplicates: bool = False


class FileImportIn(BaseModel):
    file_paths: list[str]
    allow_duplicates: bool = False


class MetadataUpdateIn(BaseModel):
    account_id: str | None = None
    title: str = Field(default="", max_length=100)
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    category_id: str = "22"
    default_language: str = "en"
    default_audio_language: str = "en"
    privacy_status: str = "private"
    publish_at: datetime | None = None
    timezone: str = "Asia/Kolkata"
    made_for_kids: bool = False
    age_restricted: bool = False
    playlist_id: str | None = None
    playlist_title: str | None = None
    license: str = "youtube"
    embeddable: bool = True
    comment_status: str = "allow_all"
    paid_product_placement: bool = False
    contains_synthetic_media: bool = False
    recording_date: str | None = None
    recording_location: dict[str, Any] | None = None
    is_draft: bool = True
    ai_approved: bool | None = None


class CopyMetadataIn(BaseModel):
    source_video_id: str
    target_video_ids: list[str]
    account_id: str | None = None
    include_schedule: bool = False


class BulkMetadataEditIn(BaseModel):
    video_ids: list[str]
    account_id: str | None = None
    category_id: str | None = None
    default_language: str | None = None
    privacy_status: str | None = None
    made_for_kids: bool | None = None
    tags_append: list[str] = Field(default_factory=list)
    description_append: str | None = None
    playlist_id: str | None = None


class AIProviderCreateIn(BaseModel):
    provider: str
    nickname: str
    api_key: str = ""
    base_url: str | None = None
    preferred_order: int = 100
    daily_spend_limit_usd: float | None = None
    monthly_spend_limit_usd: float | None = None
    rpm_limit: int = 30


class AIProviderUpdateIn(BaseModel):
    nickname: str | None = None
    enabled: bool | None = None
    preferred_order: int | None = None
    base_url: str | None = None
    daily_spend_limit_usd: float | None = None
    monthly_spend_limit_usd: float | None = None
    rpm_limit: int | None = None
    api_key: str | None = None


class AIRouterPolicyIn(BaseModel):
    auto_select: bool = True
    manual_model_id: str | None = None
    preferred_provider: str | None = None
    fallback_provider: str | None = None
    daily_spend_limit_usd: float = 5.0
    monthly_spend_limit_usd: float = 50.0
    max_rpm: int = 30
    disable_expensive_models: bool = False


class AIGenerateIn(BaseModel):
    analyze_video_content: bool = False
    writing_style: str = "informative"
    custom_instructions: str = ""
    target_field: str | None = None
    account_id: str | None = None


class AIBulkGenerateIn(BaseModel):
    video_ids: list[str]
    analyze_video_content: bool = False
    writing_style: str = "informative"
    custom_instructions: str = ""
    account_id: str | None = None


class BulkUploadCreateIn(BaseModel):
    video_ids: list[str]
    account_ids: list[str]
    dry_run: bool = True
    scheduled_publish_at: datetime | None = None
    allow_duplicate_job: bool = False


class ChannelRuleUpdateIn(BaseModel):
    timezone: str = "Asia/Kolkata"
    daily_limit: int = 2
    posting_times: list[str] = Field(default_factory=lambda: ["10:00", "18:00"])


class ScheduleCreateIn(BaseModel):
    video_id: str
    account_id: str
    scheduled_at_local: str
    timezone: str = "Asia/Kolkata"
    dry_run: bool = False


class ScheduleMoveIn(BaseModel):
    scheduled_at_utc: datetime


class BulkAutoScheduleIn(BaseModel):
    video_ids: list[str]
    account_id: str
    start_date_local: str | None = None
    dry_run: bool = False


class CampaignCreateIn(BaseModel):
    external_campaign_id: str | None = None
    name: str
    platform: str = "youtube"
    reward_rate: str = ""
    requirements_text: str = ""
    submission_url: str | None = None
    deadline_utc: datetime | None = None
    status: str = "active"
    auto_submit_enabled: bool = True
    max_submit_window_minutes: int = 30


class CampaignAccountLinkIn(BaseModel):
    account_id: str
    is_connected: bool = True
    is_verified: bool = True
    eligibility_status: str = "eligible"
    notes: str | None = None


class AssignCampaignVideosIn(BaseModel):
    video_ids: list[str]
    account_ids: list[str]
    campaign_id: str


class ConfirmSubmissionIn(BaseModel):
    external_submission_id: str | None = None
    notes: str | None = None


class SettingsUpdateIn(BaseModel):
    default_timezone: str | None = None
    dry_run_mode: bool | None = None
    desktop_notifications_enabled: bool | None = None
    max_concurrent_uploads: int | None = None
    upload_delay_seconds: int | None = None
    max_uploads_per_hour: int | None = None
    default_daily_upload_limit: int | None = None
    studio_auth_enabled: bool | None = None
    studio_auth_password: str | None = None
