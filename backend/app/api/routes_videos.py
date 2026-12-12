from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import require_studio_auth
from app.core.config import STORAGE_ROOT, THUMBNAILS_DIR
from app.database.session import get_db
from app.models.entities import Video, VideoCampaignAssignment, VideoMetadata
from app.schemas.models import (
    BulkMetadataEditIn,
    CopyMetadataIn,
    FileImportIn,
    FolderScanIn,
    MetadataUpdateIn,
)
from app.services.video.scanner import (
    SUPPORTED_VIDEO_EXTENSIONS,
    import_file_list,
    import_video_file,
    scan_folder,
)
from app.services.video.thumbnail import optimize_thumbnail_for_youtube, validate_thumbnail_file

router = APIRouter(prefix="/api/videos", tags=["videos"], dependencies=[Depends(require_studio_auth)])

IMPORTS_DIR = STORAGE_ROOT / "imports"
IMPORTS_DIR.mkdir(parents=True, exist_ok=True)


def _serialize_metadata(m: VideoMetadata | None) -> dict[str, Any] | None:
    if not m:
        return None
    return {
        "id": m.id,
        "video_id": m.video_id,
        "account_id": m.account_id,
        "title": m.title,
        "description": m.description,
        "tags": m.tags_json or [],
        "category_id": m.category_id,
        "default_language": m.default_language,
        "default_audio_language": m.default_audio_language,
        "privacy_status": m.privacy_status,
        "publish_at": m.publish_at,
        "timezone": m.timezone,
        "made_for_kids": m.made_for_kids,
        "age_restricted": m.age_restricted,
        "playlist_id": m.playlist_id,
        "playlist_title": m.playlist_title,
        "license": m.license,
        "embeddable": m.embeddable,
        "comment_status": m.comment_status,
        "paid_product_placement": m.paid_product_placement,
        "contains_synthetic_media": m.contains_synthetic_media,
        "recording_date": m.recording_date,
        "recording_location": m.recording_location,
        "thumbnail_path": m.thumbnail_path,
        "ai_suggestions": m.ai_suggestions_json,
        "ai_generated": m.ai_generated,
        "ai_approved": m.ai_approved,
        "is_draft": m.is_draft,
        "updated_at": m.updated_at,
    }


def _serialize_video(db: Session, v: Video) -> dict[str, Any]:
    default_meta = (
        db.query(VideoMetadata)
        .filter(VideoMetadata.video_id == v.id, VideoMetadata.account_id.is_(None))
        .first()
    )
    assignments = db.query(VideoCampaignAssignment).filter(VideoCampaignAssignment.video_id == v.id).all()
    return {
        "id": v.id,
        "file_path": v.file_path,
        "filename": v.filename,
        "file_size": v.file_size,
        "checksum_sha256": v.checksum_sha256,
        "duration_seconds": v.duration_seconds,
        "width": v.width,
        "height": v.height,
        "fps": v.fps,
        "video_codec": v.video_codec,
        "audio_codec": v.audio_codec,
        "aspect_ratio": v.aspect_ratio,
        "file_created_at": v.file_created_at,
        "thumbnail_path": v.thumbnail_path,
        "import_source": v.import_source,
        "is_duplicate": v.is_duplicate,
        "duplicate_of_id": v.duplicate_of_id,
        "status": v.status,
        "created_at": v.created_at,
        "metadata": _serialize_metadata(default_meta),
        "campaign_assignments": [
            {"account_id": a.account_id, "campaign_id": a.campaign_id} for a in assignments
        ],
    }


@router.get("")
def list_videos(
    search: str | None = Query(default=None),
    show_duplicates: bool = Query(default=True),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    q = db.query(Video)
    if search:
        q = q.filter(Video.filename.ilike(f"%{search}%"))
    if not show_duplicates:
        q = q.filter(Video.is_duplicate.is_(False))
    total = q.count()
    items = q.order_by(Video.created_at.desc()).offset(offset).limit(limit).all()
    return {"total": total, "videos": [_serialize_video(db, v) for v in items]}


@router.post("/scan-folder")
def api_scan_folder(payload: FolderScanIn, db: Session = Depends(get_db)):
    try:
        return scan_folder(
            db,
            folder_path=payload.folder_path,
            recursive=payload.recursive,
            allow_duplicates=payload.allow_duplicates,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/import-files")
def api_import_files(payload: FileImportIn, db: Session = Depends(get_db)):
    return import_file_list(
        db,
        file_paths=payload.file_paths,
        allow_duplicates=payload.allow_duplicates,
        import_source="file_picker",
    )


@router.post("/upload-drop")
def api_upload_drop(
    files: list[UploadFile] = File(...),
    allow_duplicates: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    """Ingest drag-and-drop browser files into local imports storage without modifying originals."""
    imported_ids: list[str] = []
    duplicates_skipped: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []

    for up in files:
        fname = Path(up.filename or "video.mp4").name
        ext = Path(fname).suffix.lower()
        if ext not in SUPPORTED_VIDEO_EXTENSIONS:
            errors.append({"file": fname, "error": f"Unsupported extension {ext}"})
            continue
        dest = IMPORTS_DIR / fname
        counter = 1
        while dest.exists():
            dest = IMPORTS_DIR / f"{Path(fname).stem}_{counter}{ext}"
            counter += 1
        with dest.open("wb") as out_f:
            shutil.copyfileobj(up.file, out_f)
        vid, tag = import_video_file(db, dest, import_source="drag_drop", allow_duplicates=allow_duplicates)
        if tag in ("imported", "duplicate_imported") and vid:
            imported_ids.append(vid.id)
        elif tag == "duplicate_skipped" and vid:
            dest.unlink(missing_ok=True)
            duplicates_skipped.append({"file": fname, "duplicate_of_id": vid.id, "duplicate_of": vid.filename})

    db.commit()
    return {
        "imported_count": len(imported_ids),
        "imported_ids": imported_ids,
        "duplicate_skipped_count": len(duplicates_skipped),
        "duplicates_skipped": duplicates_skipped,
        "errors": errors,
    }


@router.get("/{video_id}")
def get_video(video_id: str, account_id: str | None = None, db: Session = Depends(get_db)):
    v = db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    data = _serialize_video(db, v)
    if account_id:
        acct_meta = (
            db.query(VideoMetadata)
            .filter(VideoMetadata.video_id == v.id, VideoMetadata.account_id == account_id)
            .first()
        )
        if acct_meta:
            data["account_metadata"] = _serialize_metadata(acct_meta)
    return data


@router.get("/{video_id}/stream")
def stream_video(video_id: str, request: Request, db: Session = Depends(get_db)):
    """Stream local video with HTTP Range support for smooth seeking in the preview player."""
    v = db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    path = Path(v.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Source video file missing on disk.")

    file_size = path.stat().st_size
    range_header = request.headers.get("range")
    ext = path.suffix.lower()
    mime = {
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mov": "video/quicktime",
        ".mkv": "video/x-matroska",
        ".avi": "video/x-msvideo",
    }.get(ext, "application/octet-stream")

    if range_header:
        byte_range = range_header.replace("bytes=", "").split("-")
        start = int(byte_range[0]) if byte_range[0] else 0
        end = int(byte_range[1]) if len(byte_range) > 1 and byte_range[1] else min(start + 2 * 1024 * 1024 - 1, file_size - 1)
        end = min(end, file_size - 1)
        length = end - start + 1

        def iter_range():
            with path.open("rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        return StreamingResponse(
            iter_range(),
            status_code=206,
            media_type=mime,
            headers={
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(length),
            },
        )
    return FileResponse(path, media_type=mime)


@router.get("/{video_id}/thumbnail")
def get_thumbnail(video_id: str, account_id: str | None = None, db: Session = Depends(get_db)):
    v = db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    meta = None
    if account_id:
        meta = db.query(VideoMetadata).filter(VideoMetadata.video_id == v.id, VideoMetadata.account_id == account_id).first()
    if not meta:
        meta = db.query(VideoMetadata).filter(VideoMetadata.video_id == v.id, VideoMetadata.account_id.is_(None)).first()

    tpath_str = (meta.thumbnail_path if meta and meta.thumbnail_path else None) or v.thumbnail_path
    if not tpath_str or not Path(tpath_str).exists():
        raise HTTPException(status_code=404, detail="No thumbnail available.")
    return FileResponse(tpath_str)


@router.post("/{video_id}/thumbnail")
def upload_thumbnail(
    video_id: str,
    file: UploadFile = File(...),
    auto_optimize: bool = Query(default=False),
    account_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    v = db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")

    suffix = Path(file.filename or "thumb.jpg").suffix.lower() or ".jpg"
    raw_dest = THUMBNAILS_DIR / f"{video_id}_{account_id or 'default'}_raw{suffix}"
    final_dest = THUMBNAILS_DIR / f"{video_id}_{account_id or 'default'}_custom.jpg"
    with raw_dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    validation = validate_thumbnail_file(raw_dest)
    if not validation["valid"]:
        if auto_optimize:
            optimize_thumbnail_for_youtube(raw_dest, final_dest)
            raw_dest.unlink(missing_ok=True)
            validation = validate_thumbnail_file(final_dest)
            saved_path = final_dest
        else:
            raw_dest.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail={"message": "Invalid thumbnail", "validation": validation})
    else:
        saved_path = raw_dest

    meta = (
        db.query(VideoMetadata)
        .filter(VideoMetadata.video_id == v.id, VideoMetadata.account_id == account_id)
        .first()
    )
    if not meta:
        meta = VideoMetadata(video_id=v.id, account_id=account_id, title=Path(v.filename).stem[:100])
        db.add(meta)
    meta.thumbnail_path = str(saved_path)
    if not account_id:
        v.thumbnail_path = str(saved_path)
    db.commit()
    return {"thumbnail_path": str(saved_path), "validation": validation}


@router.delete("/{video_id}/thumbnail")
def remove_thumbnail(video_id: str, account_id: str | None = None, db: Session = Depends(get_db)):
    v = db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    meta = db.query(VideoMetadata).filter(VideoMetadata.video_id == v.id, VideoMetadata.account_id == account_id).first()
    if meta:
        meta.thumbnail_path = None
    if not account_id:
        v.thumbnail_path = None
    db.commit()
    return {"ok": True}


@router.put("/{video_id}/metadata")
def update_metadata(video_id: str, payload: MetadataUpdateIn, db: Session = Depends(get_db)):
    v = db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")

    meta = (
        db.query(VideoMetadata)
        .filter(VideoMetadata.video_id == v.id, VideoMetadata.account_id == payload.account_id)
        .first()
    )
    if not meta:
        meta = VideoMetadata(video_id=v.id, account_id=payload.account_id)
        db.add(meta)

    meta.title = payload.title[:100]
    meta.description = payload.description
    meta.tags_json = [t.strip() for t in payload.tags if t.strip()]
    meta.category_id = payload.category_id
    meta.default_language = payload.default_language
    meta.default_audio_language = payload.default_audio_language
    meta.privacy_status = "private" if payload.publish_at else payload.privacy_status
    meta.publish_at = payload.publish_at
    meta.timezone = payload.timezone
    meta.made_for_kids = payload.made_for_kids
    meta.age_restricted = payload.age_restricted
    meta.playlist_id = payload.playlist_id
    meta.playlist_title = payload.playlist_title
    meta.license = payload.license
    meta.embeddable = payload.embeddable
    meta.comment_status = payload.comment_status
    meta.paid_product_placement = payload.paid_product_placement
    meta.contains_synthetic_media = payload.contains_synthetic_media
    meta.recording_date = payload.recording_date
    meta.recording_location = payload.recording_location
    meta.is_draft = payload.is_draft
    if payload.ai_approved is not None:
        meta.ai_approved = payload.ai_approved

    if not payload.is_draft and v.status == "imported":
        v.status = "ready"

    db.commit()
    db.refresh(meta)
    return _serialize_metadata(meta)


@router.post("/copy-metadata")
def copy_metadata(payload: CopyMetadataIn, db: Session = Depends(get_db)):
    src = (
        db.query(VideoMetadata)
        .filter(VideoMetadata.video_id == payload.source_video_id, VideoMetadata.account_id == payload.account_id)
        .first()
    ) or (
        db.query(VideoMetadata)
        .filter(VideoMetadata.video_id == payload.source_video_id, VideoMetadata.account_id.is_(None))
        .first()
    )
    if not src:
        raise HTTPException(status_code=404, detail="Source metadata not found.")

    updated = 0
    for tid in payload.target_video_ids:
        if tid == payload.source_video_id:
            continue
        vid = db.get(Video, tid)
        if not vid:
            continue
        tgt = (
            db.query(VideoMetadata)
            .filter(VideoMetadata.video_id == tid, VideoMetadata.account_id == payload.account_id)
            .first()
        )
        if not tgt:
            tgt = VideoMetadata(video_id=tid, account_id=payload.account_id)
            db.add(tgt)
        tgt.title = src.title
        tgt.description = src.description
        tgt.tags_json = list(src.tags_json or [])
        tgt.category_id = src.category_id
        tgt.default_language = src.default_language
        tgt.default_audio_language = src.default_audio_language
        tgt.privacy_status = src.privacy_status
        if payload.include_schedule:
            tgt.publish_at = src.publish_at
            tgt.timezone = src.timezone
        tgt.made_for_kids = src.made_for_kids
        tgt.age_restricted = src.age_restricted
        tgt.playlist_id = src.playlist_id
        tgt.playlist_title = src.playlist_title
        tgt.license = src.license
        tgt.embeddable = src.embeddable
        tgt.comment_status = src.comment_status
        tgt.paid_product_placement = src.paid_product_placement
        tgt.contains_synthetic_media = src.contains_synthetic_media
        updated += 1

    db.commit()
    return {"copied_to_count": updated}


@router.post("/bulk-metadata")
def bulk_edit_metadata(payload: BulkMetadataEditIn, db: Session = Depends(get_db)):
    updated = 0
    for vid_id in payload.video_ids:
        vid = db.get(Video, vid_id)
        if not vid:
            continue
        meta = (
            db.query(VideoMetadata)
            .filter(VideoMetadata.video_id == vid_id, VideoMetadata.account_id == payload.account_id)
            .first()
        )
        if not meta:
            meta = VideoMetadata(video_id=vid_id, account_id=payload.account_id, title=Path(vid.filename).stem[:100])
            db.add(meta)
        if payload.category_id is not None:
            meta.category_id = payload.category_id
        if payload.default_language is not None:
            meta.default_language = payload.default_language
        if payload.privacy_status is not None:
            meta.privacy_status = payload.privacy_status
        if payload.made_for_kids is not None:
            meta.made_for_kids = payload.made_for_kids
        if payload.playlist_id is not None:
            meta.playlist_id = payload.playlist_id
        if payload.tags_append:
            existing = list(meta.tags_json or [])
            for t in payload.tags_append:
                if t.strip() and t.strip() not in existing:
                    existing.append(t.strip())
            meta.tags_json = existing
        if payload.description_append:
            meta.description = (meta.description + "\n\n" + payload.description_append).strip()
        updated += 1

    db.commit()
    return {"updated_count": updated}


@router.delete("/{video_id}")
def remove_video_from_library(
    video_id: str,
    delete_source_file: bool = Query(default=False),
    confirm_source_deletion: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Remove video from library. Source file on disk is NEVER deleted unless explicitly verified."""
    v = db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    file_deleted = False
    if delete_source_file:
        if confirm_source_deletion != f"DELETE:{v.filename}":
            raise HTTPException(
                status_code=400,
                detail=f"Explicit confirmation required: pass confirm_source_deletion='DELETE:{v.filename}'.",
            )
        p = Path(v.file_path)
        if p.exists():
            p.unlink()
            file_deleted = True

    db.delete(v)
    db.commit()
    return {"ok": True, "source_file_deleted": file_deleted}
