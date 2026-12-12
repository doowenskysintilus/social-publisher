"""Authentication and object-ownership helpers for protected routes."""
from __future__ import annotations

from functools import wraps
from typing import Any, Callable, TypeVar, cast

from flask import g
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.models import User
from app.repositories.user import UserRepository
from app.utils.errors import AuthenticationError, AuthorizationError

ViewFunction = TypeVar("ViewFunction", bound=Callable[..., Any])


def get_current_user() -> User:
    """Resolve the JWT identity to an active, non-deleted local user.

    A valid JWT is not sufficient on its own: disabling or deleting an account
    must revoke access on the very next request.
    """
    identity = get_jwt_identity()
    if identity is None:
        raise AuthenticationError("Authentication is required.")

    cached = getattr(g, "current_user", None)
    if cached is not None and str(cached.id) == str(identity):
        if cached.is_active and cached.deleted_at is None:
            return cached
        raise AuthenticationError("This user account is not active.")

    user = UserRepository().get_by_id(str(identity))
    if user is None or not user.is_active or user.deleted_at is not None:
        raise AuthenticationError("This user account is not active.")
    g.current_user = user
    return user


def current_user() -> User:
    """Alias intended for route and service code."""
    return get_current_user()


def auth_required(view: ViewFunction) -> ViewFunction:
    """Require a valid JWT cookie and an active local user."""

    @wraps(view)
    @jwt_required()
    def wrapped(*args: Any, **kwargs: Any):
        get_current_user()
        return view(*args, **kwargs)

    return cast(ViewFunction, wrapped)


login_required = auth_required


def ensure_ownership(resource: Any, user: User | None = None) -> Any:
    """Return ``resource`` only when it belongs to the authenticated user."""
    actor = user or get_current_user()
    owner_id = getattr(resource, "user_id", None)
    if owner_id is None or str(owner_id) != str(actor.id):
        raise AuthorizationError("You do not have access to this resource.")
    return resource


def owns_resource(resource: Any, user: User | None = None) -> bool:
    """Boolean counterpart to :func:`ensure_ownership`."""
    try:
        ensure_ownership(resource, user)
    except (AuthenticationError, AuthorizationError):
        return False
    return True


assert_ownership = ensure_ownership
