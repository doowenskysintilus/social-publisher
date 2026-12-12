"""Authenticated encryption for OAuth tokens and PKCE verifiers."""
from __future__ import annotations

import os
from collections.abc import Iterable

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from flask import current_app, has_app_context

from app.utils.errors import AppError, ConfigurationError

# A process-local fallback is convenient for isolated tests which deliberately
# omit TOKEN_ENCRYPTION_KEY. It is never used when TESTING is false.
_TEST_FALLBACK_KEY = Fernet.generate_key()


def _running_tests() -> bool:
    if has_app_context():
        return bool(current_app.config.get("TESTING", False))
    return (
        os.getenv("APP_ENV", "").lower() == "testing"
        or os.getenv("FLASK_ENV", "").lower() == "testing"
        or "PYTEST_CURRENT_TEST" in os.environ
    )


def _configured_keys() -> str | bytes | Iterable[str | bytes] | None:
    if has_app_context():
        keys = current_app.config.get("TOKEN_ENCRYPTION_KEYS")
        if keys:
            return keys
        key = current_app.config.get("TOKEN_ENCRYPTION_KEY")
        if key:
            return key

    keys = os.getenv("TOKEN_ENCRYPTION_KEYS")
    if keys:
        return keys
    return os.getenv("TOKEN_ENCRYPTION_KEY")


def _split_keys(value: str | bytes | Iterable[str | bytes] | None) -> list[bytes]:
    if value is None:
        return []
    if isinstance(value, bytes):
        candidates: list[str | bytes] = [value]
    elif isinstance(value, str):
        candidates = value.split(",")
    else:
        candidates = list(value)

    result: list[bytes] = []
    for candidate in candidates:
        if isinstance(candidate, bytes):
            key = candidate.strip()
        elif isinstance(candidate, str):
            key = candidate.strip().encode("ascii")
        else:
            raise ConfigurationError(
                "Token encryption keys must be Fernet keys.",
                code="TOKEN_ENCRYPTION_KEY_INVALID",
            )
        if key:
            result.append(key)
    return result


class TokenCipher:
    """Encrypt UTF-8 secrets with Fernet, optionally accepting rotated keys.

    The first configured key encrypts new values. Additional keys can decrypt
    older values through :class:`cryptography.fernet.MultiFernet`.
    """

    def __init__(self, keys: str | bytes | Iterable[str | bytes] | None = None) -> None:
        configured = _configured_keys() if keys is None else keys
        parsed = _split_keys(configured)
        if not parsed and _running_tests():
            parsed = [_TEST_FALLBACK_KEY]
        if not parsed:
            raise ConfigurationError(
                "TOKEN_ENCRYPTION_KEY must be configured.",
                code="TOKEN_ENCRYPTION_KEY_MISSING",
            )

        try:
            fernets = [Fernet(key) for key in parsed]
        except (TypeError, ValueError) as exc:
            raise ConfigurationError(
                "TOKEN_ENCRYPTION_KEY contains an invalid Fernet key.",
                code="TOKEN_ENCRYPTION_KEY_INVALID",
            ) from exc

        self._fernet: Fernet | MultiFernet = (
            fernets[0] if len(fernets) == 1 else MultiFernet(fernets)
        )

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a non-empty string and return an ASCII Fernet token."""
        if not isinstance(plaintext, str):
            raise TypeError("The value to encrypt must be a string.")
        if not plaintext:
            raise ValueError("The value to encrypt must not be empty.")
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt a Fernet token, failing closed without exposing its value."""
        if not isinstance(ciphertext, str) or not ciphertext:
            raise AppError(
                "The encrypted value is invalid.",
                code="TOKEN_DECRYPTION_FAILED",
                status_code=500,
            )
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeError, TypeError, ValueError) as exc:
            raise AppError(
                "The encrypted value could not be decrypted.",
                code="TOKEN_DECRYPTION_FAILED",
                status_code=500,
            ) from exc

    def rotate(self, ciphertext: str) -> str:
        """Re-encrypt a value with the first (current) key.

        With one key this is equivalent to decrypting and encrypting again.
        ``MultiFernet.rotate`` is used where available so rotation retains its
        authenticated, fail-closed behaviour.
        """
        if not isinstance(ciphertext, str) or not ciphertext:
            raise AppError(
                "The encrypted value is invalid.",
                code="TOKEN_DECRYPTION_FAILED",
                status_code=500,
            )
        try:
            if isinstance(self._fernet, MultiFernet):
                return self._fernet.rotate(ciphertext.encode("ascii")).decode("ascii")
            return self.encrypt(self.decrypt(ciphertext))
        except InvalidToken as exc:
            raise AppError(
                "The encrypted value could not be decrypted.",
                code="TOKEN_DECRYPTION_FAILED",
                status_code=500,
            ) from exc
