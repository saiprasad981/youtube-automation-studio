export interface YouTubeAccount {
  id: string;
  channel_id: string;
  channel_title: string;
  channel_url: string;
  thumbnail_url: string | null;
  status: string;
  token_expires_at: string | null;
  scopes: string[];
  last_error: string | null;
  last_checked_at: string | null;
  daily_upload_limit: number;
  uploads_today: number;
  created_at: string;
}

export interface VideoMetadata {
  id: string;
  video_id: string;
  account_id: string | null;
  title: string;
  description: string;
  tags: string[];
  category_id: string;
  default_language: string;
  default_audio_language: string;
  privacy_status: "public" | "private" | "unlisted";
  publish_at: string | null;
  timezone: string;
  made_for_kids: boolean;
  age_restricted: boolean;
  playlist_id: string | null;
  playlist_title: string | null;
  license: "youtube" | "creativeCommon";
  embeddable: boolean;
  comment_status: string;
  paid_product_placement: boolean;
  contains_synthetic_media: boolean;
  recording_date: string | null;
  recording_location: Record<string, unknown> | null;
  thumbnail_path: string | null;
  ai_suggestions: Record<string, any> | null;
  ai_generated: boolean;
  ai_approved: boolean;
  is_draft: boolean;
  updated_at: string;
}

export interface VideoItem {
  id: string;
  file_path: string;
  filename: string;
  file_size: number;
  checksum_sha256: string;
  duration_seconds: number | null;
  width: number | null;
  height: number | null;
  fps: number | null;
  video_codec: string | null;
  audio_codec: string | null;
  aspect_ratio: string | null;
  file_created_at: string | null;
  thumbnail_path: string | null;
  import_source: string;
  is_duplicate: boolean;
  duplicate_of_id: string | null;
  status: string;
  created_at: string;
  metadata: VideoMetadata | null;
  campaign_assignments: { account_id: string; campaign_id: string }[];
}

export interface UploadJob {
  id: string;
  video_id: string;
  video_filename: string;
  account_id: string;
  channel_title: string;
  title: string;
  status: string;
  progress_pct: number;
  bytes_uploaded: number;
  total_bytes: number;
  upload_speed_bps: number;
  eta_seconds: number | null;
  youtube_video_id: string | null;
  youtube_url: string | null;
  scheduled_publish_at: string | null;
  retry_count: number;
  max_retries: number;
  error_code: string | null;
  error_message: string | null;
  dry_run: boolean;
  verified_at: string | null;
  created_at: string;
}

export interface ScheduleRule {
  id: string;
  account_id: string;
  channel_title: string;
  timezone: string;
  daily_limit: number;
  posting_times: string[];
}

export interface ScheduleItem {
  id: string;
  account_id: string;
  channel_title: string;
  video_id: string | null;
  video_filename: string;
  upload_job_id: string | null;
  timezone: string;
  scheduled_at_utc: string | null;
  status: string;
}

export interface Campaign {
  id: string;
  external_campaign_id: string | null;
  name: string;
  source: string;
  platform: string;
  reward_rate: string;
  requirements_text: string;
  submission_url: string | null;
  deadline_utc: string | null;
  status: string;
  auto_submit_enabled: boolean;
  max_submit_window_minutes: number;
  connected_accounts: {
    id: string;
    account_id: string;
    channel_title: string;
    is_connected: boolean;
    is_verified: boolean;
    eligibility_status: string;
    notes: string | null;
  }[];
}

export interface RewardSubmission {
  id: string;
  upload_job_id: string;
  video_id: string;
  video_filename: string;
  account_id: string;
  channel_title: string;
  campaign_id: string;
  campaign_name: string;
  youtube_video_id: string | null;
  youtube_url: string | null;
  external_submission_id: string | null;
  submission_method: string;
  status: string;
  public_detected_at: string | null;
  deadline_at: string | null;
  submitted_at: string | null;
  rejection_reason: string | null;
  retry_count: number;
  created_at: string;
}

export interface AIModelInfo {
  id: string;
  provider_id: string;
  model_identifier: string;
  display_name: string;
  capabilities: string[];
  context_window: number;
  input_cost_per_1m: number;
  output_cost_per_1m: number;
  is_expensive: boolean;
  available: boolean;
  avg_latency_ms: number | null;
  rpm_limit: number;
}

export interface AIProviderInfo {
  id: string;
  provider: string;
  nickname: string;
  masked_key: string;
  base_url: string | null;
  enabled: boolean;
  preferred_order: number;
  daily_spend_limit_usd: number | null;
  monthly_spend_limit_usd: number | null;
  rpm_limit: number;
  last_success_at: string | null;
  last_error: string | null;
  rate_limit_reset_at: string | null;
  models: AIModelInfo[];
}

export interface StudioNotification {
  id: string;
  category: string;
  severity: "info" | "success" | "warning" | "error" | "urgent";
  title: string;
  message: string;
  action_url: string | null;
  related_entity_type: string | null;
  related_entity_id: string | null;
  is_read: boolean;
  created_at: string;
}
