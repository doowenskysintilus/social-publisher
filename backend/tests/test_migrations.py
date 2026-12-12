from __future__ import annotations

from flask_migrate import downgrade, upgrade
from sqlalchemy import inspect

from app import create_app
from app.config import TestingConfig


def test_initial_migration_upgrade_and_downgrade(tmp_path):
    class Config(TestingConfig):
        STORAGE_ROOT = str(tmp_path / "storage")
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'migration.db'}"
        RATELIMIT_ENABLED = False

    app = create_app(Config)
    with app.app_context():
        upgrade()
        tables = set(inspect(app.extensions["sqlalchemy"].engine).get_table_names())
        expected = {"users", "social_accounts", "oauth_credentials", "oauth_states", "media_files", "publications", "publication_targets", "publication_logs", "platform_settings", "audit_logs"}
        assert expected.issubset(tables)
        downgrade(revision="base")
        remaining = set(inspect(app.extensions["sqlalchemy"].engine).get_table_names())
        assert not expected.intersection(remaining)
