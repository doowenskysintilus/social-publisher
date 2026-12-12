from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from flask import current_app

from app.utils.errors import AppError, ConfigurationError


class TokenCipher:
    """Authenticated encryption for OAuth secrets, with optional key rotation."""

    def __init__(self, keys: list[str] | None = None) -> None:
        configured = keys if keys is not None else [
            item.strip() for item in current_app.config.get("TOKEN_ENCRYPTION_KEY", "").split(",") if item.strip()
        ]
        if not configured:
            raise ConfigurationError("TOKEN_ENCRYPTION_KEY is required for OAuth credential storage.")
        try:
            self._fernet = MultiFernet([Fernet(key.encode("ascii")) for key in configured])
        except (ValueError, UnicodeError) as exc:
            raise ConfigurationError("TOKEN_ENCRYPTION_KEY contains an invalid Fernet key.") from exc

    def encrypt(self, plaintext: str) -> str:
        if not isinstance(plaintext, str) or not plaintext:
            raise ValueError("A non-empty string is required for encryption.")
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError, UnicodeError) as exc:
            raise AppError(
                "An encrypted credential could not be decrypted. Reauthorization is required.",
                code="CREDENTIAL_DECRYPTION_FAILED",
                status_code=500,
            ) from exc

    def rotate(self, ciphertext: str) -> str:
        try:
            return self._fernet.rotate(ciphertext.encode("ascii")).decode("ascii")
        except InvalidToken as exc:
            raise AppError("Credential key rotation failed.", code="CREDENTIAL_DECRYPTION_FAILED", status_code=500) from exc
