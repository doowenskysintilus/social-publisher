from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.dialects import mysql
from sqlalchemy.types import TypeDecorator

from app.extensions import db


def uuid_str() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Stored as naive UTC, always read back timezone-aware."""

    impl = db.DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(mysql.DATETIME(fsp=6) if dialect.name == "mysql" else db.DateTime())

    def process_bind_param(self, value, dialect):
        if value is None or value.tzinfo is None:
            return value
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=timezone.utc)


class UUIDPrimaryKeyMixin:
    id = db.Column(db.String(36), primary_key=True, default=uuid_str)


class TimestampMixin:
    created_at = db.Column(UTCDateTime, nullable=False, default=utc_now)
    updated_at = db.Column(UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now)


class SoftDeleteMixin:
    deleted_at = db.Column(UTCDateTime, nullable=True, index=True)
