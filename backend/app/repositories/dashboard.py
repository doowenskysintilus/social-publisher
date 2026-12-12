from __future__ import annotations

from sqlalchemy import func, select

from app.extensions import db
from app.models import (
    AccountStatus,
    Platform,
    Publication,
    PublicationLog,
    PublicationStatus,
    PublicationTarget,
    SocialAccount,
    project_accounts,
)


class DashboardRepository:
    def snapshot(self, user_id: str, project_id: str | None = None) -> dict:
        in_project = [Publication.project_id == project_id] if project_id else []
        # Combined with the owner filter, so another user's project id reveals nothing.
        page_in_project = [SocialAccount.id.in_(
            select(project_accounts.c.social_account_id).where(project_accounts.c.project_id == project_id)
        )] if project_id else []
        connected = db.session.scalar(
            select(func.count(SocialAccount.id)).where(
                SocialAccount.user_id == user_id,
                SocialAccount.status == AccountStatus.CONNECTED.value,
                SocialAccount.deleted_at.is_(None),
                *page_in_project,
            )
        ) or 0
        total = db.session.scalar(
            select(func.count(Publication.id)).where(
                Publication.user_id == user_id,
                Publication.deleted_at.is_(None),
                *in_project,
            )
        ) or 0

        publication_counts = dict(
            db.session.execute(
                select(Publication.status, func.count(Publication.id)).where(
                    Publication.user_id == user_id,
                    Publication.deleted_at.is_(None),
                    *in_project,
                ).group_by(Publication.status)
            ).all()
        )
        target_status_counts = dict(
            db.session.execute(
                select(PublicationTarget.status, func.count(PublicationTarget.id))
                .join(Publication, Publication.id == PublicationTarget.publication_id)
                .where(Publication.user_id == user_id, Publication.deleted_at.is_(None), *in_project)
                .group_by(PublicationTarget.status)
            ).all()
        )
        distribution = {platform.value: 0 for platform in Platform}
        distribution.update(
            dict(
                db.session.execute(
                    select(PublicationTarget.platform, func.count(PublicationTarget.id))
                    .join(Publication, Publication.id == PublicationTarget.publication_id)
                    .where(Publication.user_id == user_id, Publication.deleted_at.is_(None), *in_project)
                    .group_by(PublicationTarget.platform)
                ).all()
            )
        )

        log_rows = db.session.scalars(
            select(PublicationLog)
            .join(Publication, Publication.id == PublicationLog.publication_id)
            .where(Publication.user_id == user_id, *in_project)
            .order_by(PublicationLog.created_at.desc())
            .limit(10)
        ).all()
        activities = []
        for log in log_rows:
            target = next((item for item in log.publication.targets if item.id == log.target_id), None)
            activities.append(
                {
                    "id": log.id,
                    "event": log.event,
                    "message": log.message,
                    "level": log.level,
                    "created_at": log.created_at.isoformat(),
                    "platform": target.platform if target else None,
                }
            )

        return {
            "connected_accounts": int(connected),
            "total_publications": int(total),
            "successful_publications": int(publication_counts.get(PublicationStatus.PUBLISHED.value, 0)),
            "failed_publications": int(publication_counts.get(PublicationStatus.FAILED.value, 0)),
            "recent_activity": activities,
            "platform_distribution": distribution,
            "publication_status": {status.value: int(target_status_counts.get(status.value, 0)) for status in PublicationStatus},
        }
