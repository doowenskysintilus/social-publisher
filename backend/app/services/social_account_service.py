from __future__ import annotations

from sqlalchemy import select

from app.extensions import db
from app.models import AccountStatus, SocialAccount, User
from app.models.mixins import utc_now
from app.platforms.base.models import ConnectedAccount
from app.security.audit import audit
from app.services.credential_service import CredentialService
from app.utils.errors import NotFoundError


class SocialAccountService:
    def __init__(self, credentials: CredentialService | None = None) -> None:
        self.credentials = credentials or CredentialService()

    def connect(self, user: User, platform: str, connection: ConnectedAccount) -> SocialAccount:
        info = connection.info
        account = db.session.scalar(
            select(SocialAccount).where(
                SocialAccount.user_id == user.id,
                SocialAccount.platform == platform,
                SocialAccount.platform_account_id == info.platform_account_id,
            )
        )
        if account is None:
            account = SocialAccount(
                user_id=user.id,
                platform=platform,
                platform_account_id=info.platform_account_id,
            )
            db.session.add(account)
        account.display_name = info.display_name
        account.username = info.username
        account.avatar_url = info.avatar_url
        account.account_data = info.data
        account.deleted_at = None
        account.disconnected_at = None
        account.status = AccountStatus.CONNECTED.value
        account.connected_at = utc_now()
        db.session.flush()
        self.credentials.save_tokens(account, connection.tokens)
        audit("account.connect", "social_account", user_id=user.id, resource_id=account.id, details={"platform": platform})
        db.session.commit()
        return account

    def owned(self, user_id: str, account_id: str) -> SocialAccount:
        account = db.session.scalar(
            select(SocialAccount).where(
                SocialAccount.id == account_id,
                SocialAccount.user_id == user_id,
                SocialAccount.deleted_at.is_(None),
            )
        )
        if not account:
            raise NotFoundError("Social account not found.")
        return account

    def disconnect(self, user_id: str, account_id: str) -> SocialAccount:
        account = self.owned(user_id, account_id)
        account.status = AccountStatus.REVOKED.value
        account.deleted_at = utc_now()
        account.disconnected_at = account.deleted_at
        if account.credential:
            db.session.delete(account.credential)
        audit("account.disconnect", "social_account", user_id=user_id, resource_id=account.id, details={"platform": account.platform})
        db.session.commit()
        return account
