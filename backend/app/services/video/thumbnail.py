from __future__ import annotations

from pathlib import Path
from typing import Any
from PIL import Image

MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024  # 2 MB YouTube limit
MIN_THUMBNAIL_WIDTH = 640
ALLOWED_FORMATS = {"JPEG", "PNG"}


def validate_thumbnail_file(path: Path) -> dict[str, Any]:
    """Validate custom thumbnail against YouTube API rules using Pillow."""
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Thumbnail file not found: {path}")

    size_bytes = path.stat().st_size
    errors: list[str] = []
    warnings: list[str] = []

    if size_bytes > MAX_THUMBNAIL_BYTES:
        errors.append(
            f"Thumbnail size ({size_bytes / (1024 * 1024):.2f} MB) exceeds YouTube's 2 MB limit."
        )
    if size_bytes == 0:
        errors.append("Thumbnail file is empty.")

    width = 0
    height = 0
    img_format = ""
    try:
        with Image.open(path) as img:
            width, height = img.size
            img_format = (img.format or "").upper()
            if img_format not in ALLOWED_FORMATS:
                errors.append(f"Unsupported format '{img_format}'. YouTube supports JPEG and PNG.")
            if width < MIN_THUMBNAIL_WIDTH:
                errors.append(
                    f"Width ({width}px) is below YouTube's minimum required 640px width."
                )
            elif width < 1280 or height < 720:
                warnings.append(
                    f"Dimensions are {width}x{height}. YouTube recommends at least 1280x720."
                )
            if height > 0:
                ratio = width / height
                if abs(ratio - 16 / 9) > 0.08:
                    warnings.append(
                        f"Aspect ratio ({width}:{height}) differs from the recommended 16:9 ratio."
                    )
    except Exception as exc:
        errors.append(f"Invalid or corrupted image file: {exc}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "width": width,
        "height": height,
        "format": img_format,
        "size_bytes": size_bytes,
    }


def optimize_thumbnail_for_youtube(src_path: Path, dst_path: Path) -> Path:
    """Convert/resize thumbnail to compliant 1280x720 JPEG <= 2MB when requested."""
    with Image.open(src_path) as img:
        rgb = img.convert("RGB")
        rgb.thumbnail((1280, 720), Image.Resampling.LANCZOS)
        quality = 92
        while quality >= 60:
            rgb.save(dst_path, format="JPEG", quality=quality, optimize=True)
            if dst_path.stat().st_size <= MAX_THUMBNAIL_BYTES:
                break
            quality -= 8
    return dst_path
