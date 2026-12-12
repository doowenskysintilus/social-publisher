from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from uuid import uuid4

from flask import current_app
from werkzeug.datastructures import FileStorage

from app.utils.errors import ValidationError

ALLOWED_MEDIA = {
    ".jpg": ("IMAGE", "image/jpeg"),
    ".jpeg": ("IMAGE", "image/jpeg"),
    ".png": ("IMAGE", "image/png"),
    ".webp": ("IMAGE", "image/webp"),
    ".mp4": ("VIDEO", "video/mp4"),
    ".mov": ("VIDEO", "video/quicktime"),
    ".webm": ("VIDEO", "video/webm"),
}


@dataclass(frozen=True)
class StoredUpload:
    path: Path
    original_filename: str
    extension: str
    byte_size: int
    checksum: str


def safe_display_name(filename: str | None) -> str:
    value = PureWindowsPath((filename or "").replace("/", "\\")).name
    value = re.sub(r"[\x00-\x1f\x7f]", "", value).strip().strip(".")
    if not value:
        raise ValidationError("A filename is required.", code="INVALID_FILENAME")
    return value[:255]


def store_upload(file: FileStorage) -> StoredUpload:
    original = safe_display_name(file.filename)
    extension = Path(original).suffix.lower()
    if extension not in ALLOWED_MEDIA:
        raise ValidationError(
            "Unsupported file extension. Allowed: JPG, JPEG, PNG, WebP, MP4, MOV, WebM.",
            code="UNSUPPORTED_MEDIA_TYPE",
        )
    if extension == ".jpeg":
        extension = ".jpg"
    temp_root = Path(current_app.config["STORAGE_ROOT"], "temp")
    temp_root.mkdir(parents=True, exist_ok=True)
    path = temp_root / f"{uuid4()}.upload"
    digest = hashlib.sha256()
    size = 0
    maximum = current_app.config["MAX_CONTENT_LENGTH"]
    try:
        with path.open("xb") as output:
            while True:
                chunk = file.stream.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > maximum:
                    raise ValidationError("The uploaded file exceeds the configured size limit.", code="FILE_TOO_LARGE", status_code=413)
                digest.update(chunk)
                output.write(chunk)
        if size == 0:
            raise ValidationError("The uploaded file is empty.", code="EMPTY_FILE")
        return StoredUpload(path, original, extension, size, digest.hexdigest())
    except Exception:
        path.unlink(missing_ok=True)
        raise


def safe_storage_path(storage_key: str, *, create_parent: bool = False) -> Path:
    root = Path(current_app.config["STORAGE_ROOT"]).resolve()
    path = (root / storage_key).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValidationError("Invalid storage path.", code="INVALID_MEDIA_PATH") from exc
    if create_parent:
        path.parent.mkdir(parents=True, exist_ok=True)
    return path


def move_to_storage(upload: StoredUpload, storage_key: str) -> Path:
    destination = safe_storage_path(storage_key, create_parent=True)
    os.replace(upload.path, destination)
    return destination
