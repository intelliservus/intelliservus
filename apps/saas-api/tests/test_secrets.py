from __future__ import annotations

import base64

import pytest

from saas_api.modules.channel_mapping.secrets import SecretStore, SecretStoreError

KEY = base64.b64encode(b"k" * 32).decode()


def make_store() -> SecretStore:
    store = SecretStore.from_config(KEY)
    assert store is not None
    return store


def test_roundtrip() -> None:
    store = make_store()

    ciphertext = store.encrypt(scope="chatwoot_webhook", ref_key="1", plaintext="top-secret")

    assert ciphertext != b"top-secret"
    assert store.decrypt(
        scope="chatwoot_webhook", ref_key="1", ciphertext=ciphertext
    ) == "top-secret"


def test_tampered_ciphertext_is_rejected() -> None:
    store = make_store()
    ciphertext = bytearray(
        store.encrypt(scope="chatwoot_webhook", ref_key="1", plaintext="top-secret")
    )
    ciphertext[-1] ^= 0xFF

    with pytest.raises(SecretStoreError):
        store.decrypt(scope="chatwoot_webhook", ref_key="1", ciphertext=bytes(ciphertext))


def test_ciphertext_bound_to_scope_and_ref_key() -> None:
    store = make_store()
    ciphertext = store.encrypt(scope="chatwoot_webhook", ref_key="1", plaintext="top-secret")

    with pytest.raises(SecretStoreError):
        store.decrypt(scope="chatwoot_webhook", ref_key="2", ciphertext=ciphertext)


def test_invalid_key_config() -> None:
    with pytest.raises(SecretStoreError):
        SecretStore.from_config("not-base64!")

    with pytest.raises(SecretStoreError):
        SecretStore.from_config(base64.b64encode(b"short").decode())

    assert SecretStore.from_config("") is None
