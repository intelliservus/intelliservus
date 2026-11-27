from __future__ import annotations

from psycopg_pool import AsyncConnectionPool

from saas_api.common.config import Settings
from saas_api.database.transaction import tenant_context
from saas_api.modules.channel_mapping.repositories import SecretsRepository
from saas_api.modules.channel_mapping.secrets import SecretStore
from saas_api.modules.channel_mapping.token import (
    PLATFORM_REF_KEY,
    SECRET_SCOPE_PLATFORM,
    resolve_platform_token,
)


async def test_stored_platform_token_overrides_env(
    app_pool: AsyncConnectionPool, settings: Settings, clean_db: None
) -> None:
    store = SecretStore.from_config(settings.secret_encryption_key)
    assert store is not None
    ciphertext = store.encrypt(
        scope=SECRET_SCOPE_PLATFORM, ref_key=PLATFORM_REF_KEY, plaintext="stored-token"
    )
    async with tenant_context(app_pool, None) as conn:
        await SecretsRepository(conn).upsert(
            scope=SECRET_SCOPE_PLATFORM,
            ref_key=PLATFORM_REF_KEY,
            ciphertext=ciphertext,
            key_version=1,
        )

    assert (
        await resolve_platform_token(app_pool, store, settings) == "stored-token"
    )


async def test_falls_back_to_env_when_unset(
    app_pool: AsyncConnectionPool, settings: Settings, clean_db: None
) -> None:
    store = SecretStore.from_config(settings.secret_encryption_key)

    assert (
        await resolve_platform_token(app_pool, store, settings)
        == settings.chatwoot_platform_token
    )
    assert (
        await resolve_platform_token(app_pool, None, settings)
        == settings.chatwoot_platform_token
    )
