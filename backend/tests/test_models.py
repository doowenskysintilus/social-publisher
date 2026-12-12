from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Publication, PublicationStatus, PublicationTarget


def test_targets_have_independent_statuses(user, account):
    publication = Publication(user_id=user.id, idempotency_key=str(uuid4()), request_fingerprint="a" * 64, global_caption="test", hashtags=[], status=PublicationStatus.PENDING.value)
    db.session.add(publication)
    db.session.flush()
    first = PublicationTarget(publication=publication, social_account=account, platform="facebook", status=PublicationStatus.PUBLISHED.value, caption="one", hashtags=[], platform_metadata={})
    db.session.add(first)
    db.session.commit()
    assert first.status == "PUBLISHED"
    assert publication.status == "PENDING"


def test_duplicate_target_account_rejected(user, account):
    publication = Publication(user_id=user.id, idempotency_key=str(uuid4()), request_fingerprint="b" * 64, global_caption="test", hashtags=[], status=PublicationStatus.PENDING.value)
    db.session.add_all([
        PublicationTarget(publication=publication, social_account=account, platform="facebook", caption="one", hashtags=[], platform_metadata={}),
        PublicationTarget(publication=publication, social_account=account, platform="facebook", caption="two", hashtags=[], platform_metadata={}),
    ])
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_validation_names_the_platform_and_dates_are_utc(auth_client, publication_data):
    result = auth_client.post("/api/v1/publications/validate", json=publication_data).get_json()["data"]
    assert [item["platform"] for item in result["targets"]] == ["facebook"]
    created = auth_client.post("/api/v1/publications", json=publication_data, headers={"Idempotency-Key": "utc-check-0001"})
    assert created.get_json()["data"]["created_at"].endswith("+00:00")
