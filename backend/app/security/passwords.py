"""Password hashing helpers.

Keeping these operations in one module makes it possible to change Werkzeug's
hashing policy without changing the authentication service.
"""
from __future__ import annotations

from werkzeug.security import check_password_hash, generate_password_hash


def hash_password(password: str) -> str:
    """Hash a plaintext password using Werkzeug's secure default KDF."""
    if not isinstance(password, str) or not password:
        raise ValueError("A non-empty password is required.")
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Return whether ``password`` matches ``password_hash``.

    Malformed or legacy hashes are treated as a failed authentication rather
    than leaking an implementation exception through the login endpoint.
    """
    if not isinstance(password, str) or not isinstance(password_hash, str):
        return False
    try:
        return check_password_hash(password_hash, password)
    except (TypeError, ValueError):
        return False
