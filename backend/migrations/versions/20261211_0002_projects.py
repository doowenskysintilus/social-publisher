"""Projects, their social pages, and the project of a publication.

Revision ID: 20261211_0002
Revises: 20261210_0001
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "20261211_0002"
down_revision = "20261210_0001"
branch_labels = None
depends_on = None

DATETIME = sa.DateTime(timezone=True).with_variant(mysql.DATETIME(fsp=6), "mysql")
TABLE_OPTIONS = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("created_at", DATETIME, nullable=False),
        sa.Column("updated_at", DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_projects_user_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "name", name="uq_project_user_name"),
        **TABLE_OPTIONS,
    )
    op.create_table(
        "project_accounts",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("social_account_id", sa.String(36), primary_key=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_project_accounts_project_id_projects", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["social_account_id"], ["social_accounts.id"], name="fk_project_accounts_social_account_id_social_accounts", ondelete="CASCADE"),
        **TABLE_OPTIONS,
    )
    with op.batch_alter_table("publications") as batch:
        batch.add_column(sa.Column("project_id", sa.String(36), nullable=True))
        batch.create_foreign_key("fk_publications_project_id_projects", "projects", ["project_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_publications_project_id", ["project_id"])
    with op.batch_alter_table("oauth_states") as batch:
        batch.add_column(sa.Column("project_id", sa.String(36), nullable=True))
        batch.create_foreign_key("fk_oauth_states_project_id_projects", "projects", ["project_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    with op.batch_alter_table("oauth_states") as batch:
        batch.drop_constraint("fk_oauth_states_project_id_projects", type_="foreignkey")
        batch.drop_column("project_id")
    with op.batch_alter_table("publications") as batch:
        batch.drop_constraint("fk_publications_project_id_projects", type_="foreignkey")
        batch.drop_index("ix_publications_project_id")
        batch.drop_column("project_id")
    op.drop_table("project_accounts")
    op.drop_table("projects")
