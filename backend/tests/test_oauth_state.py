from __future__ import annotations

from datetime import timedelta

import pytest

from app.extensions import db
from app.models import User
from app.models.mixins import utc_now
from app.services.oauth_state_service import OAuthStateService
from app.utils.errors import AuthenticationError


def test_state_single_use_and_pkce(app, user):
    service = OAuthStateService()
    issued = service.create(user.id, "youtube", "https://app.test/callback", use_pkce=True)
    assert issued.state and issued.code_challenge
    record = service.consume(user.id, "youtube", issued.state, "https://app.test/callback")
    verifier = service.code_verifier(record)
    assert verifier and len(verifier) >= 43
    with pytest.raises(AuthenticationError):
        service.consume(user.id, "youtube", issued.state, "https://app.test/callback")


def test_state_binding_and_expiration(app, user):
    service = OAuthStateService()
    issued = service.create(user.id, "facebook", "https://app.test/callback")
    with pytest.raises(AuthenticationError):
        service.consume(user.id, "tiktok", issued.state, "https://app.test/callback")
    second = service.create(user.id, "facebook", "https://app.test/callback")
    from app.models import OAuthState
    from sqlalchemy import select
    record = db.session.scalar(select(OAuthState).where(OAuthState.state_hash == service._hash(second.state)))
    record.expires_at = utc_now() - timedelta(seconds=1)
    db.session.commit()
    with pytest.raises(AuthenticationError):
        service.consume(user.id, "facebook", second.state, "https://app.test/callback")


def test_state_cannot_be_consumed_by_another_user(app, user):
    other = User(email="other@example.test", display_name="Other", password_hash="hash")
    db.session.add(other)
    db.session.commit()
    service = OAuthStateService()
    issued = service.create(user.id, "youtube", "https://app.test/callback")
    with pytest.raises(AuthenticationError):
        service.consume(other.id, "youtube", issued.state, "https://app.test/callback")
