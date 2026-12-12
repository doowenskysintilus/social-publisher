from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app.security.encryption import TokenCipher
from app.utils.errors import AppError, ConfigurationError


def test_encrypt_decrypt_never_stores_plaintext(app):
    key = Fernet.generate_key().decode()
    cipher = TokenCipher([key])
    encrypted = cipher.encrypt("secret-access-token")
    assert "secret-access-token" not in encrypted
    assert cipher.decrypt(encrypted) == "secret-access-token"


def test_key_rotation_and_wrong_key(app):
    old = Fernet.generate_key().decode()
    new = Fernet.generate_key().decode()
    encrypted = TokenCipher([old]).encrypt("refresh-token")
    rotating = TokenCipher([new, old])
    assert rotating.decrypt(encrypted) == "refresh-token"
    rotated = rotating.rotate(encrypted)
    assert TokenCipher([new]).decrypt(rotated) == "refresh-token"
    with pytest.raises(AppError):
        TokenCipher([Fernet.generate_key().decode()]).decrypt(encrypted)


def test_missing_key_fails_closed(app):
    with pytest.raises(ConfigurationError):
        TokenCipher([])
