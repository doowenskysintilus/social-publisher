from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from app.models import MediaFile
from app.models.mixins import utc_now
from app.utils.errors import NotFoundError


def expiry_from(seconds) -> object:
    try:
        value = int(seconds)
    except (TypeError, ValueError):
        return None
    return utc_now() + timedelta(seconds=max(0, value))


def caption_with_hashtags(caption: str, hashtags: list[str]) -> str:
    text = (caption or "").strip()
    existing = text.casefold()
    tags = []
    for item in hashtags or []:
        tag = str(item).strip().lstrip("#")
        if tag and f"#{tag.casefold()}" not in existing and tag.casefold() not in {value.casefold() for value in tags}:
            tags.append(tag)
    return " ".join(filter(None, [text, " ".join(f"#{tag}" for tag in tags)]))


def local_media_path(media: MediaFile, storage_root: str) -> Path:
    root = Path(storage_root).resolve()
    candidate = (root / media.storage_key).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise NotFoundError("The media path is invalid.", code="INVALID_MEDIA_PATH") from exc
    if not candidate.is_file():
        raise NotFoundError("The media file is no longer available on local storage.", code="MEDIA_FILE_MISSING")
    return candidate
