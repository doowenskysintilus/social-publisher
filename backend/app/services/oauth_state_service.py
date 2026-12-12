from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta

from flask import current_app

from app.extensions import db
from app.models import OAuthState
from app.models.mixins import utc_now
from app.repositories.oauth_state import OAuthStateRepository
from app.security.encryption import TokenCipher
from app.utils.errors import AuthenticationError


@dataclass(frozen=True, slots=True)
class AuthorizationState:
    state: str
    code_challenge: str | None = None


class OAuthStateService:
    def __init__(self, repository: OAuthStateRepository | None = None, cipher: TokenCipher | None = None) -> None:
        self.repository = repository or OAuthStateRepository()
        self.cipher = cipher or TokenCipher()

    @staticmethod
    def _hash(state: str) -> str:
        return hashlib.sha256(state.encode("utf-8")).hexdigest()

    def create(self, user_id: str, platform: str, redirect_uri: str, *, use_pkce: bool = False, project_id: str | None = None) -> AuthorizationState:
        raw_state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64) if use_pkce else None
        challenge = None
        if verifier:
            digest = hashlib.sha256(verifier.encode("ascii")).digest()
            challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        record = OAuthState(
            user_id=user_id,
            platform=platform,
            state_hash=self._hash(raw_state),
            code_verifier_encrypted=self.cipher.encrypt(verifier) if verifier else None,
            redirect_uri=redirect_uri,
            project_id=project_id,
            expires_at=utc_now() + timedelta(minutes=current_app.config["OAUTH_STATE_TTL_MINUTES"]),
        )
        self.repository.add(record)
        db.session.commit()
        return AuthorizationState(raw_state, challenge)

    def consume(self, user_id: str, platform: str, state: str, redirect_uri: str) -> OAuthState:
        if not state:
            self._reject()
        state_hash = self._hash(state)
        record = self.repository.get_for_update(state_hash)
        expires_at = record.expires_at if record else None
        if expires_at and expires_at.tzinfo is None:
            from datetime import timezone

            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if (
            record is None
            or not hmac.compare_digest(record.state_hash, state_hash)
            or record.user_id != user_id
            or record.platform != platform
            or record.redirect_uri != redirect_uri
            or record.used_at is not None
            or not expires_at
            or expires_at <= utc_now()
        ):
            db.session.rollback()
            self._reject()
        record.used_at = utc_now()
        db.session.commit()
        return record

    def code_verifier(self, record: OAuthState) -> str | None:
        return self.cipher.decrypt(record.code_verifier_encrypted) if record.code_verifier_encrypted else None

    @staticmethod
    def _reject() -> None:
        raise AuthenticationError(
            "The OAuth state is invalid, expired, already used, or does not match this connection.",
            code="OAUTH_STATE_INVALID",
        )
