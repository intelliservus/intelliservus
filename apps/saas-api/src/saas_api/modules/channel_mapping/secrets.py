from __future__ import annotations

import base64
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_BYTES = 12


class SecretStoreError(RuntimeError):
    """密钥配置非法或密文不可解。"""


class SecretStore:
    """AES-GCM 信封加密：AAD 绑定 (scope, ref_key)，防止密文被挪用到别的记录。"""

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise SecretStoreError("secret encryption key must be 32 bytes")
        self._aead = AESGCM(key)

    @classmethod
    def from_config(cls, raw: str | None) -> SecretStore | None:
        if not raw:
            return None
        try:
            key = base64.b64decode(raw, validate=True)
        except ValueError as exc:
            raise SecretStoreError("SECRET_ENCRYPTION_KEY must be base64") from exc
        return cls(key)

    def encrypt(self, *, scope: str, ref_key: str, plaintext: str) -> bytes:
        nonce = os.urandom(NONCE_BYTES)
        sealed = self._aead.encrypt(nonce, plaintext.encode("utf-8"), _aad(scope, ref_key))
        return nonce + sealed

    def decrypt(self, *, scope: str, ref_key: str, ciphertext: bytes) -> str:
        if len(ciphertext) <= NONCE_BYTES:
            raise SecretStoreError("ciphertext is too short")
        nonce, sealed = ciphertext[:NONCE_BYTES], ciphertext[NONCE_BYTES:]
        try:
            return self._aead.decrypt(nonce, sealed, _aad(scope, ref_key)).decode("utf-8")
        except Exception as exc:  # noqa: BLE001 - 统一转成可诊断的领域错误
            raise SecretStoreError("ciphertext cannot be decrypted") from exc


def _aad(scope: str, ref_key: str) -> bytes:
    return f"{scope}:{ref_key}".encode()
