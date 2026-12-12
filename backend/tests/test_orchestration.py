from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest

from app.extensions import db
from app.models import AccountStatus, Publication, PublicationStatus, PublicationTarget, SocialAccount
from app.models.mixins import utc_now
from app.platforms.base import PublishResult
from app.services.publication_orchestrator import PublicationOrchestrator
from app.utils.errors import ExternalAPIError, ValidationError


def make_publication(user, targets):
    publication = Publication(
        user_id=user.id,
        idempotency_key=str(uuid4()),
        request_fingerprint="c" * 64,
        global_caption="test",
        hashtags=[],
        status=PublicationStatus.PENDING.value,
        targets=targets,
    )
    db.session.add(publication)
    db.session.commit()
    return publication


def make_target(account, *, media=None, status=PublicationStatus.PENDING.value):
    return PublicationTarget(
        social_account=account,
        platform=account.platform,
        media_file=media,
        status=status,
        caption="safe test",
        hashtags=[],
        platform_metadata={},
    )


def test_partial_failure_never_republishes_success(app, user, account, image_media, monkeypatch):
    instagram = SocialAccount(user_id=user.id, platform="instagram", platform_account_id="ig-1", display_name="IG", status=AccountStatus.CONNECTED.value, scopes=[], account_data={})
    db.session.add(instagram)
    db.session.commit()
    publication = make_publication(user, [make_target(account), make_target(instagram, media=image_media)])

    class Facebook:
        calls = 0
        def validate_publication(self, target, media): pass
        def publish_text(self, account, target):
            self.calls += 1
            return PublishResult(PublicationStatus.PUBLISHED, remote_post_id="facebook-success")

    class Instagram:
        def validate_publication(self, target, media): pass
        def publish_image(self, account, media, target):
            raise ValidationError("Permanent Instagram validation failure.", code="INSTAGRAM_PERMANENT")

    facebook = Facebook()
    class Registry:
        def get(self, platform): return facebook if platform == "facebook" else Instagram()
    monkeypatch.setattr("app.services.publication_orchestrator.load_connectors", lambda: Registry())
    orchestrator = PublicationOrchestrator()
    assert orchestrator.process_batch(limit=2) == 2
    db.session.refresh(publication)
    by_platform = {target.platform: target for target in publication.targets}
    facebook_target, instagram_target = by_platform["facebook"], by_platform["instagram"]
    assert facebook_target.status == "PUBLISHED"
    assert facebook_target.remote_post_id == "facebook-success"
    assert instagram_target.status == "FAILED"
    assert publication.status == "FAILED"
    assert facebook.calls == 1
    assert not orchestrator.process_next()
    assert facebook.calls == 1


def test_transient_retry_then_success(app, user, account, monkeypatch):
    publication = make_publication(user, [make_target(account)])

    class Connector:
        def __init__(self): self.calls = 0
        def validate_publication(self, target, media): pass
        def publish_text(self, account, target):
            self.calls += 1
            if self.calls == 1:
                raise ExternalAPIError("Temporary failure", code="TEMPORARY", retryable=True, retry_after=1)
            return PublishResult(PublicationStatus.PUBLISHED, remote_post_id="recovered")

    connector = Connector()
    class Registry:
        def get(self, platform): return connector
    monkeypatch.setattr("app.services.publication_orchestrator.load_connectors", lambda: Registry())
    orchestrator = PublicationOrchestrator()
    target = publication.targets[0]
    orchestrator.process_next()
    db.session.refresh(target)
    assert target.status == "RETRY_PENDING"
    assert target.retry_count == 1
    assert target.next_retry_at is not None
    target.next_retry_at = utc_now() - timedelta(seconds=1)
    db.session.commit()
    orchestrator.process_next()
    db.session.refresh(target)
    assert target.status == "PUBLISHED"
    assert target.remote_post_id == "recovered"
    assert connector.calls == 2


def test_permanent_error_has_no_retry(app, user, account, monkeypatch):
    publication = make_publication(user, [make_target(account)])
    class Connector:
        def validate_publication(self, target, media): pass
        def publish_text(self, account, target): raise ValidationError("No permission", code="PERMISSION_DENIED")
    class Registry:
        def get(self, platform): return Connector()
    monkeypatch.setattr("app.services.publication_orchestrator.load_connectors", lambda: Registry())
    orchestrator = PublicationOrchestrator()
    orchestrator.process_batch(limit=2)
    target = publication.targets[0]
    assert target.status == "FAILED"
    assert target.next_retry_at is None
    assert target.retry_count == 1
