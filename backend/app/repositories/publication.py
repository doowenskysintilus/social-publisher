from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import Publication, PublicationStatus, PublicationTarget, SocialAccount
from app.models.mixins import utc_now


class PublicationRepository:
    def owned(self, user_id: str, publication_id: str) -> Publication | None:
        return db.session.scalar(
            select(Publication)
            .options(joinedload(Publication.targets).joinedload(PublicationTarget.social_account))
            .where(Publication.id == publication_id, Publication.user_id == user_id, Publication.deleted_at.is_(None))
        )

    def by_idempotency_key(self, user_id: str, key: str) -> Publication | None:
        return db.session.scalar(
            select(Publication).where(Publication.user_id == user_id, Publication.idempotency_key == key)
        )

    def list(self, user_id: str, *, status: str | None, platform: str | None, page: int, per_page: int, project_id: str | None = None):
        filters = [Publication.user_id == user_id, Publication.deleted_at.is_(None)]
        if project_id:
            filters.append(Publication.project_id == project_id)
        if status:
            filters.append(Publication.status == status)
        if platform:
            filters.append(Publication.targets.any(PublicationTarget.platform == platform))
        query = select(Publication).where(*filters).order_by(Publication.created_at.desc())
        from sqlalchemy import func

        total = db.session.scalar(select(func.count(Publication.id)).where(*filters)) or 0
        items = db.session.scalars(
            query.options(joinedload(Publication.targets).joinedload(PublicationTarget.social_account))
            .offset((page - 1) * per_page)
            .limit(per_page)
        ).unique().all()
        return items, int(total)

    def claim_next(self, publication_id: str | None = None) -> tuple[PublicationTarget, str] | None:
        now = utc_now()
        stale = now - timedelta(minutes=5)
        query = (
            select(PublicationTarget)
            .join(Publication, Publication.id == PublicationTarget.publication_id)
            .join(SocialAccount, SocialAccount.id == PublicationTarget.social_account_id)
            .options(
                joinedload(PublicationTarget.publication),
                joinedload(PublicationTarget.social_account),
                joinedload(PublicationTarget.media_file),
            )
            .where(
                Publication.deleted_at.is_(None),
                SocialAccount.deleted_at.is_(None),
                PublicationTarget.status.in_([
                    PublicationStatus.PENDING.value,
                    PublicationStatus.VALIDATING.value,
                    PublicationStatus.UPLOADING.value,
                    PublicationStatus.PROCESSING.value,
                    PublicationStatus.RETRY_PENDING.value,
                ]),
                or_(PublicationTarget.next_retry_at.is_(None), PublicationTarget.next_retry_at <= now),
                or_(PublicationTarget.locked_at.is_(None), PublicationTarget.locked_at <= stale),
            )
            .order_by(PublicationTarget.created_at.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if publication_id:
            query = query.where(PublicationTarget.publication_id == publication_id)
        target = db.session.scalar(query)
        if target is None:
            db.session.rollback()
            return None
        owner = str(uuid4())
        target.lock_owner = owner
        target.locked_at = now
        target.lock_version += 1
        db.session.commit()
        return target, owner

    def release(self, target: PublicationTarget, owner: str) -> None:
        if target.lock_owner == owner:
            target.lock_owner = None
            target.locked_at = None
            target.next_retry_at = target.next_retry_at if target.status in {PublicationStatus.RETRY_PENDING.value, PublicationStatus.UPLOADING.value, PublicationStatus.PROCESSING.value} else None
        db.session.commit()
