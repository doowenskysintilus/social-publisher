from __future__ import annotations

from flask import current_app
from sqlalchemy import select

from app.extensions import db
from app.models import Project, SocialAccount, User
from app.platforms.registry import load_connectors
from app.services.oauth_state_service import OAuthStateService
from app.services.social_account_service import SocialAccountService
from app.utils.errors import NotFoundError, ValidationError


class OAuthService:
    def __init__(self, states: OAuthStateService | None = None, accounts: SocialAccountService | None = None) -> None:
        self.states = states or OAuthStateService()
        self.accounts = accounts or SocialAccountService()

    @staticmethod
    def redirect_uri(platform: str) -> str:
        specific = {
            "facebook": "FACEBOOK_OAUTH_REDIRECT_URI",
            "instagram": "INSTAGRAM_OAUTH_REDIRECT_URI",
            "youtube": "GOOGLE_OAUTH_REDIRECT_URI",
            "tiktok": "TIKTOK_OAUTH_REDIRECT_URI",
            "linkedin": "LINKEDIN_OAUTH_REDIRECT_URI",
        }.get(platform)
        if not specific:
            raise ValidationError("Unsupported OAuth platform.")
        configured = current_app.config.get(specific, "")
        if platform in {"facebook", "instagram"} and not configured:
            configured = current_app.config.get("META_OAUTH_REDIRECT_URI", "")
        return (configured or f"{current_app.config['BACKEND_URL']}/api/v1/oauth/{platform}/callback").rstrip("?")

    @staticmethod
    def _project(user: User, project_id: str) -> Project | None:
        return db.session.scalar(select(Project).where(Project.id == project_id, Project.user_id == user.id))

    def begin(self, user: User, platform: str, project_id: str | None = None) -> str:
        if project_id and not self._project(user, project_id):
            raise NotFoundError("Project not found.")
        connector = load_connectors().get(platform)
        redirect_uri = self.redirect_uri(platform)
        state = self.states.create(user.id, platform, redirect_uri, use_pkce=platform == "youtube", project_id=project_id)
        return connector.build_authorization_url(
            user,
            redirect_uri,
            state=state.state,
            code_challenge=state.code_challenge,
        )

    def complete(self, user: User, platform: str, state: str, code: str) -> tuple[list[SocialAccount], str | None]:
        connector = load_connectors().get(platform)
        redirect_uri = self.redirect_uri(platform)
        record = self.states.consume(user.id, platform, state, redirect_uri)
        verifier = self.states.code_verifier(record)
        connections = connector.connect_account(user, code, redirect_uri, code_verifier=verifier)
        accounts = [self.accounts.connect(user, platform, connection) for connection in connections]
        project = self._project(user, record.project_id) if record.project_id else None
        if project:
            project.accounts.extend(account for account in accounts if account not in project.accounts)
            db.session.commit()
        return accounts, project.id if project else None
