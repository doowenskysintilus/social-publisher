from __future__ import annotations

from sqlalchemy import select

from app.extensions import db
from app.models import OAuthState


class OAuthStateRepository:
    def get_for_update(self, state_hash: str) -> OAuthState | None:
        return db.session.scalar(select(OAuthState).where(OAuthState.state_hash == state_hash).with_for_update())

    def add(self, state: OAuthState) -> None:
        db.session.add(state)
