from __future__ import annotations

import json
import logging
import re
import subprocess
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import TEMP_DIR
from app.models.entities import Video, VideoMetadata
from app.services.ai.router import route_and_execute

logger = logging.getLogger("studio.ai.metadata")

YOUTUBE_CATEGORIES = {
    "1": "Film & Animation",
    "2": "Autos & Vehicles",
    "10": "Music",
    "15": "Pets & Animals",
    "17": "Sports",
    "20": "Gaming",
    "22": "People & Blogs",
    "23": "Comedy",
    "24": "Entertainment",
    "25": "News & Politics",
    "26": "Howto & Style",
    "27": "Education",
    "28": "Science & Technology",
}


def _extract_keyframes(video_path: Path, video_id: str, duration: float | None) -> list[bytes]:
    """Extract up to 3 JPEG keyframes into temp storage for multimodal analysis."""
    frames: list[bytes] = []
    if not video_path.exists():
        return frames
    dur = duration or 10.0
    timestamps = [max(0.5, dur * 0.15), max(1.0, dur * 0.5), max(1.5, dur * 0.85)]
    for idx, ts in enumerate(timestamps):
        out = TEMP_DIR / f"{video_id}_kf_{idx}.jpg"
        try:
            cmd = [
                "ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(video_path),
                "-frames:v", "1", "-vf", "scale=640:-1", "-q:v", "4", str(out),
            ]
            res = subprocess.run(cmd, capture_output=True, timeout=15)
            if res.returncode == 0 and out.exists():
                frames.append(out.read_bytes())
                out.unlink(missing_ok=True)
        except Exception:
            pass
    return frames


def _parse_json_response(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        brace = re.search(r"(\{.*\})", cleaned, re.DOTALL)
        if brace:
            cleaned = brace.group(1)
    return json.loads(cleaned)


def generate_video_metadata(
    db: Session,
    video: Video,
    analyze_video_content: bool = False,
    writing_style: str = "informative",
    custom_instructions: str = "",
    target_field: str | None = None,
    account_id: str | None = None,
) -> dict[str, Any]:
    """Generate YouTube metadata suggestions via the intelligent AI Model Router."""
    is_short = bool(video.aspect_ratio == "9:16" or (video.duration_seconds and video.duration_seconds <= 60))
    images = _extract_keyframes(Path(video.file_path), video.id, video.duration_seconds) if analyze_video_content else None

    task_type = "video_analysis" if analyze_video_content else (
        "simple_title" if target_field == "titles" else "description"
    )

    system_prompt = (
        "You are an expert YouTube metadata strategist writing in American English. "
        "Strict rules: Titles and descriptions must accurately reflect the actual video filename and content. "
        "Do NOT generate misleading clickbait, fabricated claims, or keyword stuffing. "
        "Return ONLY valid JSON matching the requested schema."
    )

    schema_desc = (
        '{\n'
        '  "titles": ["5 distinct, relevant titles under 100 chars"],\n'
        '  "descriptions": ["3 distinct, accurate descriptions with natural formatting"],\n'
        '  "tags": ["10 to 15 relevant tags without # symbol"],\n'
        '  "hashtags": ["#Tag1", "#Tag2", "#Tag3"],\n'
        '  "category_id": "22",\n'
        '  "category_name": "People & Blogs",\n'
        '  "thumbnail_text_suggestions": ["3 short punchy 2-4 word thumbnail overlays"],\n'
        '  "pinned_comment_suggestions": ["2 engaging pinned comment ideas"]\n'
        '}'
    )
    if target_field:
        field_instruction = f"Regenerate ONLY the '{target_field}' field (still return valid JSON containing '{target_field}')."
    else:
        field_instruction = "Generate all fields in the JSON schema."

    prompt = (
        f"Video filename: {video.filename}\n"
        f"Duration (seconds): {video.duration_seconds}\n"
        f"Resolution: {video.width}x{video.height} ({video.aspect_ratio})\n"
        f"Format type: {'YouTube Short (vertical/short-form)' if is_short else 'Standard YouTube video'}\n"
        f"Writing style: {writing_style}\n"
        f"Language: American English\n"
        f"Available YouTube categories: {json.dumps(YOUTUBE_CATEGORIES)}\n"
        f"Custom instructions: {custom_instructions or 'None'}\n\n"
        f"{field_instruction}\n\n"
        f"Expected JSON format:\n{schema_desc}"
    )

    ai_result = route_and_execute(
        db,
        task_type=task_type,
        prompt=prompt,
        system_prompt=system_prompt,
        video_id=video.id,
        image_bytes_list=images,
    )

    parsed = _parse_json_response(ai_result["text"])

    meta = (
        db.query(VideoMetadata)
        .filter(VideoMetadata.video_id == video.id, VideoMetadata.account_id == account_id)
        .first()
    )
    if not meta:
        meta = VideoMetadata(video_id=video.id, account_id=account_id)
        db.add(meta)

    existing_suggestions = dict(meta.ai_suggestions_json or {})
    if target_field and target_field in parsed:
        existing_suggestions[target_field] = parsed[target_field]
    else:
        existing_suggestions.update(parsed)

    existing_suggestions["_model_used"] = {
        "provider": ai_result["provider"],
        "provider_nickname": ai_result["provider_nickname"],
        "model_identifier": ai_result["model_identifier"],
        "fallback_used": ai_result["fallback_used"],
        "estimated_cost_usd": ai_result["estimated_cost_usd"],
        "latency_ms": ai_result["latency_ms"],
    }
    meta.ai_suggestions_json = existing_suggestions
    meta.ai_generated = True
    # Respect approval setting: never auto-approve unless user explicitly turns on auto-approval
    meta.ai_approved = False
    db.commit()
    db.refresh(meta)

    return {
        "video_id": video.id,
        "suggestions": existing_suggestions,
        "model_used": existing_suggestions["_model_used"],
    }
