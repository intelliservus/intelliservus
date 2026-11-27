from __future__ import annotations

from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...database.transaction import tenant_context
from .repositories import SecretsRepository
from .secrets import SecretStore, SecretStoreError

SECRET_SCOPE_PLATFORM = "chatwoot_platform"
PLATFORM_REF_KEY = "default"


async def resolve_platform_token(
    pool: AsyncConnectionPool,
    store: SecretStore | None,
    settings: Settings,
) -> str:
    """优先使用信封加密存储的 PlatformApp token，未配置时回退到进程环境变量。"""
    if store is not None:
        async with tenant_context(pool, None) as conn:
            record = await SecretsRepository(conn).get(
                SECRET_SCOPE_PLATFORM, PLATFORM_REF_KEY
            )
        if record is not None:
            try:
                return store.decrypt(
                    scope=SECRET_SCOPE_PLATFORM,
                    ref_key=PLATFORM_REF_KEY,
                    ciphertext=record.ciphertext,
                )
            except SecretStoreError:
                pass
    return settings.chatwoot_platform_token
