from __future__ import annotations

from app.extensions import db

from .mixins import UTCDateTime, TimestampMixin, UUIDPrimaryKeyMixin


class OAuthCredential(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "oauth_credentials"

    social_account_id = db.Column(
        db.String(36),
        db.ForeignKey("social_accounts.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    access_token_encrypted = db.Column(db.Text, nullable=False)
    refresh_token_encrypted = db.Column(db.Text, nullable=True)
    token_type = db.Column(db.String(50), nullable=False, default="Bearer")
    expires_at = db.Column(UTCDateTime, nullable=True, index=True)
    refresh_expires_at = db.Column(UTCDateTime, nullable=True)
    scopes = db.Column(db.JSON, nullable=False, default=list)
    encryption_version = db.Column(db.Integer, nullable=False, default=1)

    social_account = db.relationship("SocialAccount", back_populates="credential")


class OAuthState(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "oauth_states"
    __table_args__ = (
        db.Index("ix_oauth_states_expiry_used", "expires_at", "used_at"),
    )

    user_id = db.Column(db.String(36), db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    platform = db.Column(db.String(32), nullable=False)
    state_hash = db.Column(db.String(64), nullable=False, unique=True)
    code_verifier_encrypted = db.Column(db.Text, nullable=True)
    redirect_uri = db.Column(db.String(2048), nullable=False)
    # Set when the connection was started from a project: the new pages are added to it.
    project_id = db.Column(db.String(36), db.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    expires_at = db.Column(UTCDateTime, nullable=False)
    used_at = db.Column(UTCDateTime, nullable=True)
