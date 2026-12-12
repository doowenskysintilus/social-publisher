"""Initial normalized Social Publisher schema.

Revision ID: 20261210_0001
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "20261210_0001"
down_revision = None
branch_labels = None
depends_on = None

STATUSES = "('PENDING','VALIDATING','UPLOADING','PROCESSING','PUBLISHED','FAILED','RETRY_PENDING','CANCELLED')"
DATETIME = sa.DateTime(timezone=True).with_variant(mysql.DATETIME(fsp=6), "mysql")
TABLE_OPTIONS = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}


def pk():
    return sa.Column("id", sa.String(36), primary_key=True)


def timestamps():
    return [
        sa.Column("created_at", DATETIME, nullable=False),
        sa.Column("updated_at", DATETIME, nullable=False),
    ]


def soft_delete():
    return sa.Column("deleted_at", DATETIME, nullable=True)


def upgrade() -> None:
    op.create_table(
        "users", pk(),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(100), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_login_at", DATETIME, nullable=True),
        *timestamps(), soft_delete(),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_deleted_at", "users", ["deleted_at"])

    op.create_table(
        "social_accounts", pk(),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("platform_account_id", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("username", sa.String(255), nullable=True),
        sa.Column("avatar_url", sa.String(2048), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("account_data", sa.JSON(), nullable=False),
        sa.Column("connected_at", DATETIME, nullable=True),
        sa.Column("disconnected_at", DATETIME, nullable=True),
        sa.Column("last_refreshed_at", DATETIME, nullable=True),
        sa.Column("last_error", sa.String(500), nullable=True),
        *timestamps(), soft_delete(),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_social_accounts_user_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "platform", "platform_account_id", name="uq_social_account_identity"),
        sa.CheckConstraint("platform IN ('tiktok','instagram','facebook','youtube','linkedin')", name="ck_social_accounts_social_account_platform"),
        sa.CheckConstraint("status IN ('PENDING','CONNECTED','EXPIRED','REVOKED','ERROR')", name="ck_social_accounts_social_account_status"),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_social_accounts_user_status", "social_accounts", ["user_id", "status"])
    op.create_index("ix_social_accounts_deleted_at", "social_accounts", ["deleted_at"])

    op.create_table(
        "oauth_credentials", pk(),
        sa.Column("social_account_id", sa.String(36), nullable=False),
        sa.Column("access_token_encrypted", sa.Text(), nullable=False),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=True),
        sa.Column("token_type", sa.String(50), nullable=False),
        sa.Column("expires_at", DATETIME, nullable=True),
        sa.Column("refresh_expires_at", DATETIME, nullable=True),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("encryption_version", sa.Integer(), nullable=False),
        *timestamps(),
        sa.ForeignKeyConstraint(["social_account_id"], ["social_accounts.id"], name="fk_oauth_credentials_social_account_id_social_accounts", ondelete="CASCADE"),
        sa.UniqueConstraint("social_account_id", name="uq_oauth_credentials_social_account_id"),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_oauth_credentials_expires_at", "oauth_credentials", ["expires_at"])

    op.create_table(
        "oauth_states", pk(),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("state_hash", sa.String(64), nullable=False),
        sa.Column("code_verifier_encrypted", sa.Text(), nullable=True),
        sa.Column("redirect_uri", sa.String(2048), nullable=False),
        sa.Column("expires_at", DATETIME, nullable=False),
        sa.Column("used_at", DATETIME, nullable=True),
        *timestamps(),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_oauth_states_user_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("state_hash", name="uq_oauth_states_state_hash"),
        sa.Index("ix_oauth_states_expiry_used", "expires_at", "used_at"),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "media_files", pk(),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False),
        sa.Column("thumbnail_key", sa.String(500), nullable=True),
        sa.Column("media_type", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("extension", sa.String(16), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("checksum_sha256", sa.String(64), nullable=False),
        sa.Column("media_metadata", sa.JSON(), nullable=False),
        sa.Column("processing_error", sa.String(500), nullable=True),
        *timestamps(), soft_delete(),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_media_files_user_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "checksum_sha256", name="uq_media_user_checksum"),
        sa.UniqueConstraint("storage_key", name="uq_media_files_storage_key"),
        sa.CheckConstraint("media_type IN ('IMAGE','VIDEO')", name="ck_media_files_media_type"),
        sa.CheckConstraint("status IN ('UPLOADING','PROCESSING','READY','FAILED')", name="ck_media_files_media_status"),
        sa.Index("ix_media_user_created", "user_id", "created_at"),
        sa.Index("ix_media_user_type_status", "user_id", "media_type", "status"),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_media_files_deleted_at", "media_files", ["deleted_at"])

    op.create_table(
        "publications", pk(),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("global_caption", sa.Text(), nullable=False),
        sa.Column("hashtags", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("scheduled_at", DATETIME, nullable=True),
        sa.Column("completed_at", DATETIME, nullable=True),
        *timestamps(), soft_delete(),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_publications_user_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_publication_user_idempotency"),
        sa.CheckConstraint(f"status IN {STATUSES}", name="ck_publications_publication_status"),
        sa.Index("ix_publications_user_created", "user_id", "created_at"),
        sa.Index("ix_publications_status_updated", "status", "updated_at"),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_publications_deleted_at", "publications", ["deleted_at"])

    op.create_table(
        "publication_targets", pk(),
        sa.Column("publication_id", sa.String(36), nullable=False),
        sa.Column("social_account_id", sa.String(36), nullable=False),
        sa.Column("media_file_id", sa.String(36), nullable=True),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("caption", sa.Text(), nullable=False),
        sa.Column("title", sa.String(500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("hashtags", sa.JSON(), nullable=False),
        sa.Column("platform_metadata", sa.JSON(), nullable=False),
        sa.Column("remote_post_id", sa.String(512), nullable=True),
        sa.Column("remote_upload_id", sa.String(2048), nullable=True),
        sa.Column("upload_session_encrypted", sa.Text(), nullable=True),
        sa.Column("remote_status", sa.String(100), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("locked_at", DATETIME, nullable=True),
        sa.Column("lock_owner", sa.String(36), nullable=True),
        sa.Column("next_retry_at", DATETIME, nullable=True),
        sa.Column("last_error_code", sa.String(100), nullable=True),
        sa.Column("last_error_message", sa.String(1000), nullable=True),
        sa.Column("retry_after", sa.Integer(), nullable=True),
        sa.Column("started_at", DATETIME, nullable=True),
        sa.Column("published_at", DATETIME, nullable=True),
        sa.Column("completed_at", DATETIME, nullable=True),
        sa.Column("lock_version", sa.Integer(), nullable=False),
        *timestamps(),
        sa.ForeignKeyConstraint(["publication_id"], ["publications.id"], name="fk_publication_targets_publication_id_publications", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["social_account_id"], ["social_accounts.id"], name="fk_publication_targets_social_account_id_social_accounts"),
        sa.ForeignKeyConstraint(["media_file_id"], ["media_files.id"], name="fk_publication_targets_media_file_id_media_files"),
        sa.UniqueConstraint("publication_id", "social_account_id", name="uq_target_publication_account"),
        sa.CheckConstraint(f"status IN {STATUSES}", name="ck_publication_targets_publication_target_status"),
        sa.CheckConstraint("platform IN ('tiktok','instagram','facebook','youtube','linkedin')", name="ck_publication_targets_target_platform"),
        sa.Index("ix_targets_status_retry", "status", "next_retry_at"),
        sa.Index("ix_targets_account_created", "social_account_id", "created_at"),
        sa.Index("ix_targets_remote_post", "platform", "remote_post_id"),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "publication_logs", pk(),
        sa.Column("publication_id", sa.String(36), nullable=False),
        sa.Column("target_id", sa.String(36), nullable=True),
        sa.Column("level", sa.String(16), nullable=False),
        sa.Column("event", sa.String(100), nullable=False),
        sa.Column("message", sa.String(1000), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        *timestamps(),
        sa.ForeignKeyConstraint(["publication_id"], ["publications.id"], name="fk_publication_logs_publication_id_publications", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["publication_targets.id"], name="fk_publication_logs_target_id_publication_targets", ondelete="CASCADE"),
        sa.Index("ix_publication_logs_publication_created", "publication_id", "created_at"),
        sa.Index("ix_publication_logs_target_created", "target_id", "created_at"),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "platform_settings", pk(),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False),
        *timestamps(),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_platform_settings_user_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "platform", name="uq_platform_setting_user_platform"),
        sa.CheckConstraint("platform IN ('tiktok','instagram','facebook','youtube','linkedin')", name="ck_platform_settings_setting_platform"),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "audit_logs", pk(),
        sa.Column("user_id", sa.String(36), nullable=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(100), nullable=False),
        sa.Column("resource_id", sa.String(36), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_audit_logs_user_id_users", ondelete="SET NULL"),
        sa.Index("ix_audit_logs_user_created", "user_id", "created_at"),
        sa.Index("ix_audit_logs_resource", "resource_type", "resource_id"),
        **TABLE_OPTIONS,
    )


def downgrade() -> None:
    for table in (
        "audit_logs", "platform_settings", "publication_logs", "publication_targets",
        "publications", "media_files", "oauth_states", "oauth_credentials", "social_accounts", "users",
    ):
        op.drop_table(table)
