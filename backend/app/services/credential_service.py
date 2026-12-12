from __future__ import annotations

from datetime import timedelta

from app.extensions import db
from app.models import AccountStatus, OAuthCredential, SocialAccount
from app.models.mixins import utc_now
from app.platforms.base.models import TokenBundle
from app.security.encryption import TokenCipher
from app.utils.errors import AuthenticationError


def _as_utc(value):
    if value is None:
        return None
    from datetime import timezone

    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class CredentialService:
    def __init__(self, cipher: TokenCipher | None = None) -> None:
        self.cipher = cipher or TokenCipher()

    def save_tokens(self, account: SocialAccount, tokens: TokenBundle) -> None:
        credential = account.credential
        if credential is None:
            credential = OAuthCredential(social_account=account)
            db.session.add(credential)
        credential.access_token_encrypted = self.cipher.encrypt(tokens.access_token)
        if tokens.refresh_token:
            credential.refresh_token_encrypted = self.cipher.encrypt(tokens.refresh_token)
        credential.token_type = tokens.token_type
        credential.expires_at = tokens.expires_at
        credential.refresh_expires_at = tokens.refresh_expires_at
        credential.scopes = list(tokens.scopes)
        account.scopes = list(tokens.scopes)
        account.status = AccountStatus.CONNECTED.value
        account.last_error = None
        account.last_refreshed_at = utc_now()
        if account.connected_at is None:
            account.connected_at = account.last_refreshed_at
        db.session.commit()

    def get_access_token(self, account: SocialAccount) -> str:
        if not account.credential:
            raise AuthenticationError("This account must be authorized again.", code="REAUTHORIZATION_REQUIRED")
        return self.cipher.decrypt(account.credential.access_token_encrypted)

    def get_valid_access_token(self, account: SocialAccount) -> str:
        credential = account.credential
        if not credential:
            raise AuthenticationError("This account must be authorized again.", code="REAUTHORIZATION_REQUIRED")
        expires_at = _as_utc(credential.expires_at)
        if expires_at and expires_at <= utc_now() + timedelta(seconds=60):
            from app.platforms.registry import load_connectors

            load_connectors().get(account.platform).refresh_token(account)
            db.session.refresh(account)
        return self.get_access_token(account)

    def get_refresh_token(self, account: SocialAccount) -> str:
        if not account.credential or not account.credential.refresh_token_encrypted:
            raise AuthenticationError(
                "No refresh token is available. Reauthorization is required.",
                code="REAUTHORIZATION_REQUIRED",
            )
        return self.cipher.decrypt(account.credential.refresh_token_encrypted)

    def clear(self, account: SocialAccount) -> None:
        if account.credential:
            db.session.delete(account.credential)
            db.session.commit()
