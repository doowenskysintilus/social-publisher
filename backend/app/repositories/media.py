from __future__ import annotations

from sqlalchemy import func, or_, select

from app.extensions import db
from app.models import MediaFile


class MediaRepository:
    def owned(self, user_id: str, media_id: str) -> MediaFile | None:
        return db.session.scalar(select(MediaFile).where(MediaFile.id == media_id, MediaFile.user_id == user_id, MediaFile.deleted_at.is_(None)))

    def by_checksum(self, user_id: str, checksum: str) -> MediaFile | None:
        return db.session.scalar(select(MediaFile).where(MediaFile.user_id == user_id, MediaFile.checksum_sha256 == checksum))

    def list(self, user_id: str, *, search: str, media_type: str | None, page: int, per_page: int):
        filters = [MediaFile.user_id == user_id, MediaFile.deleted_at.is_(None)]
        if search:
            escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            filters.append(MediaFile.original_filename.ilike(f"%{escaped}%", escape="\\"))
        if media_type:
            filters.append(MediaFile.media_type == media_type)
        total = db.session.scalar(select(func.count(MediaFile.id)).where(*filters)) or 0
        items = db.session.scalars(
            select(MediaFile).where(*filters).order_by(MediaFile.created_at.desc()).offset((page - 1) * per_page).limit(per_page)
        ).all()
        return items, int(total)
