from __future__ import annotations

import hashlib
import json
import logging
import math
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import THUMBNAILS_DIR, settings
from app.core.security import validate_safe_path
from app.models.entities import Video, VideoMetadata
from app.services.audit import record_audit

logger = logging.getLogger("studio.video.scanner")

SUPPORTED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".flv", ".wmv"}


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _parse_fps(rate_str: str | None) -> float | None:
    if not rate_str or rate_str == "0/0":
        return None
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            n, d = float(num), float(den)
            return round(n / d, 3) if d else None
        except ValueError:
            return None
    try:
        return round(float(rate_str), 3)
    except ValueError:
        return None


def _compute_aspect_ratio(width: int | None, height: int | None) -> str | None:
    if not width or not height:
        return None
    g = math.gcd(width, height)
    rw, rh = width // g, height // g
    # Normalize near-standard ratios cleanly
    ratio = width / height
    if abs(ratio - 16 / 9) < 0.03:
        return "16:9"
    if abs(ratio - 9 / 16) < 0.03:
        return "9:16"
    if abs(ratio - 4 / 3) < 0.03:
        return "4:3"
    if abs(ratio - 1.0) < 0.03:
        return "1:1"
    return f"{rw}:{rh}"


def probe_video_file(file_path: Path) -> dict[str, Any]:
    """Run ffprobe on a local video file and return structured technical metadata."""
    stat = file_path.stat()
    info: dict[str, Any] = {
        "file_size": stat.st_size,
        "file_created_at": datetime.fromtimestamp(stat.st_ctime, tz=timezone.utc),
        "duration_seconds": None,
        "width": None,
        "height": None,
        "fps": None,
        "video_codec": None,
        "audio_codec": None,
        "aspect_ratio": None,
    }
    try:
        cmd = [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(file_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        if res.returncode != 0 or not res.stdout:
            return info
        data = json.loads(res.stdout)
        fmt = data.get("format", {})
        if fmt.get("duration"):
            try:
                info["duration_seconds"] = round(float(fmt["duration"]), 2)
            except ValueError:
                pass
        tags = fmt.get("tags", {})
        if tags.get("creation_time"):
            try:
                dt = datetime.fromisoformat(tags["creation_time"].replace("Z", "+00:00"))
                info["file_created_at"] = dt
            except ValueError:
                pass

        for stream in data.get("streams", []):
            if stream.get("codec_type") == "video" and not info["video_codec"]:
                info["video_codec"] = stream.get("codec_name")
                info["width"] = stream.get("width")
                info["height"] = stream.get("height")
                info["fps"] = _parse_fps(stream.get("avg_frame_rate") or stream.get("r_frame_rate"))
                info["aspect_ratio"] = _compute_aspect_ratio(info["width"], info["height"])
            elif stream.get("codec_type") == "audio" and not info["audio_codec"]:
                info["audio_codec"] = stream.get("codec_name")
    except Exception as exc:
        logger.warning("ffprobe failed for %s: %s", file_path, exc)
    return info


def extract_preview_thumbnail(file_path: Path, video_id: str, duration: float | None = None) -> Path | None:
    """Extract a JPEG frame into storage/thumbnails without modifying the source video."""
    out_path = THUMBNAILS_DIR / f"{video_id}_preview.jpg"
    seek = "00:00:01"
    if duration and duration > 2:
        seek = f"{min(max(duration * 0.1, 1.0), 10.0):.2f}"
    try:
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            seek,
            "-i",
            str(file_path),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(out_path),
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=20)
        if res.returncode == 0 and out_path.exists() and out_path.stat().st_size > 0:
            return out_path
    except Exception as exc:
        logger.debug("Preview thumbnail extraction skipped for %s: %s", file_path, exc)
    return None


def _clean_default_title(filename: str) -> str:
    stem = Path(filename).stem
    cleaned = stem.replace("_", " ").replace("-", " ").strip()
    return cleaned[:100] if cleaned else filename[:100]


def import_video_file(
    db: Session,
    file_path: Path,
    import_source: str = "folder_scan",
    allow_duplicates: bool = False,
    extract_thumbnail: bool = True,
) -> tuple[Video | None, str]:
    """
    Import a single video file. Returns (Video_or_None, status_tag)
    where status_tag is one of: 'imported', 'already_exists', 'duplicate_skipped', 'duplicate_imported', 'unsupported'.
    """
    if file_path.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
        return None, "unsupported"

    resolved_str = str(file_path.resolve())
    existing_path = db.query(Video).filter(Video.file_path == resolved_str).first()
    if existing_path:
        return existing_path, "already_exists"

    checksum = compute_sha256(file_path)
    original = (
        db.query(Video)
        .filter(Video.checksum_sha256 == checksum, Video.is_duplicate.is_(False))
        .first()
    )
    if original and not allow_duplicates:
        return original, "duplicate_skipped"

    probe = probe_video_file(file_path)
    video = Video(
        file_path=resolved_str,
        filename=file_path.name,
        file_size=probe["file_size"],
        checksum_sha256=checksum,
        duration_seconds=probe["duration_seconds"],
        width=probe["width"],
        height=probe["height"],
        fps=probe["fps"],
        video_codec=probe["video_codec"],
        audio_codec=probe["audio_codec"],
        aspect_ratio=probe["aspect_ratio"],
        file_created_at=probe["file_created_at"],
        import_source=import_source,
        is_duplicate=bool(original),
        duplicate_of_id=original.id if original else None,
        status="imported",
    )
    db.add(video)
    db.flush()

    if extract_thumbnail:
        thumb = extract_preview_thumbnail(file_path, video.id, probe["duration_seconds"])
        if thumb:
            video.thumbnail_path = str(thumb)

    default_meta = VideoMetadata(
        video_id=video.id,
        account_id=None,
        title=_clean_default_title(file_path.name),
        description="",
        tags_json=[],
        category_id="22",
        default_language="en",
        default_audio_language="en",
        privacy_status="private",
        timezone=settings.default_timezone,
        thumbnail_path=video.thumbnail_path,
        is_draft=True,
    )
    db.add(default_meta)
    db.flush()

    return video, ("duplicate_imported" if original else "imported")


def scan_folder(
    db: Session,
    folder_path: str,
    recursive: bool = True,
    allow_duplicates: bool = False,
) -> dict[str, Any]:
    root = validate_safe_path(folder_path, must_exist=True)
    if not root.is_dir():
        raise ValueError(f"Not a directory: {root}")

    iterator = root.rglob("*") if recursive else root.glob("*")
    files = sorted(
        p for p in iterator if p.is_file() and p.suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS
    )

    imported_ids: list[str] = []
    duplicate_skipped: list[dict[str, str]] = []
    already_exists: list[str] = []
    errors: list[dict[str, str]] = []

    for fpath in files:
        try:
            vid, tag = import_video_file(
                db, fpath, import_source="folder_scan", allow_duplicates=allow_duplicates
            )
            if tag in ("imported", "duplicate_imported") and vid:
                imported_ids.append(vid.id)
            elif tag == "duplicate_skipped" and vid:
                duplicate_skipped.append({"file": str(fpath), "duplicate_of_id": vid.id, "duplicate_of": vid.filename})
            elif tag == "already_exists" and vid:
                already_exists.append(vid.id)
        except Exception as exc:
            logger.error("Failed importing %s: %s", fpath, exc)
            errors.append({"file": str(fpath), "error": str(exc)})

    record_audit(
        db,
        action="folder_scanned",
        entity_type="folder",
        entity_id=str(root),
        details={
            "recursive": recursive,
            "total_found": len(files),
            "imported_count": len(imported_ids),
            "duplicates_skipped": len(duplicate_skipped),
        },
    )
    db.commit()

    return {
        "folder": str(root),
        "total_scanned": len(files),
        "imported_count": len(imported_ids),
        "imported_ids": imported_ids,
        "already_exists_count": len(already_exists),
        "duplicate_skipped_count": len(duplicate_skipped),
        "duplicates_skipped": duplicate_skipped,
        "errors": errors,
    }


def import_file_list(
    db: Session,
    file_paths: list[str],
    allow_duplicates: bool = False,
    import_source: str = "file_picker",
) -> dict[str, Any]:
    imported_ids: list[str] = []
    duplicate_skipped: list[dict[str, str]] = []
    already_exists: list[str] = []
    errors: list[dict[str, str]] = []

    for raw in file_paths:
        try:
            p = validate_safe_path(raw, must_exist=True)
            if not p.is_file():
                errors.append({"file": raw, "error": "Not a file"})
                continue
            vid, tag = import_video_file(
                db, p, import_source=import_source, allow_duplicates=allow_duplicates
            )
            if tag in ("imported", "duplicate_imported") and vid:
                imported_ids.append(vid.id)
            elif tag == "duplicate_skipped" and vid:
                duplicate_skipped.append({"file": str(p), "duplicate_of_id": vid.id, "duplicate_of": vid.filename})
            elif tag == "already_exists" and vid:
                already_exists.append(vid.id)
            elif tag == "unsupported":
                errors.append({"file": str(p), "error": f"Unsupported format: {p.suffix}"})
        except Exception as exc:
            errors.append({"file": raw, "error": str(exc)})

    db.commit()
    return {
        "imported_count": len(imported_ids),
        "imported_ids": imported_ids,
        "already_exists_count": len(already_exists),
        "duplicate_skipped_count": len(duplicate_skipped),
        "duplicates_skipped": duplicate_skipped,
        "errors": errors,
    }
