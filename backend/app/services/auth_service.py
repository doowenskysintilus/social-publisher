from __future__ import annotations

from flask_jwt_extended import get_jwt_identity
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models import User
from app.models.mixins import utc_now
from app.repositories.user import UserRepository
from app.schemas.auth import LoginSchema, RegisterSchema
from app.security.audit import audit
from app.utils.errors import AuthenticationError, ConflictError


class AuthService:
    def __init__(self, users: UserRepository | None = None) -> None:
        self.users = users or UserRepository()

    def register(self, data: RegisterSchema) -> User:
        email = str(data.email).casefold()
        if self.users.by_email(email, include_deleted=True):
            raise ConflictError("An account already exists for this email address.", code="EMAIL_ALREADY_REGISTERED")
        user = User(email=email, display_name=data.display_name, password_hash=generate_password_hash(data.password))
        self.users.add(user)
        db.session.flush()
        audit("auth.register", "user", user_id=user.id, resource_id=user.id)
        db.session.commit()
        return user

    def login(self, data: LoginSchema) -> User:
        user = self.users.by_email(str(data.email).casefold())
        if not user or not user.is_active or not check_password_hash(user.password_hash, data.password):
            raise AuthenticationError("Invalid email or password.", code="INVALID_CREDENTIALS")
        user.mark_login()
        audit("auth.login", "user", user_id=user.id, resource_id=user.id)
        db.session.commit()
        return user

    def current_user(self) -> User:
        user = self.users.get(get_jwt_identity())
        if not user or not user.is_active:
            raise AuthenticationError("The user session is no longer active.", code="SESSION_INACTIVE")
        return user

    def update_display_name(self, user: User, display_name: str) -> User:
        user.display_name = display_name
        user.updated_at = utc_now()
        audit("settings.application.update", "user", user_id=user.id, resource_id=user.id)
        db.session.commit()
        return user
