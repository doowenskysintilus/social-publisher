from __future__ import annotations

from app.extensions import db

from .mixins import TimestampMixin, UUIDPrimaryKeyMixin

# A social page can be shared by several projects.
project_accounts = db.Table(
    "project_accounts",
    db.Column("project_id", db.String(36), db.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
    db.Column("social_account_id", db.String(36), db.ForeignKey("social_accounts.id", ondelete="CASCADE"), primary_key=True),
)


class Project(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "projects"
    __table_args__ = (db.UniqueConstraint("user_id", "name", name="uq_project_user_name"),)

    user_id = db.Column(db.String(36), db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(500), nullable=False, default="")

    accounts = db.relationship("SocialAccount", secondary=project_accounts)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            # Disconnected pages stay linked so reconnecting restores them, but are hidden meanwhile.
            "accounts": [account.to_dict() for account in self.accounts if account.deleted_at is None],
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
