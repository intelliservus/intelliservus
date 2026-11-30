from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from psycopg.rows import dict_row

from ...database.repository import Repository


@dataclass(frozen=True)
class ProviderRecord:
    id: str
    name: str
    kind: str
    base_url: str
    api_key_mask: str | None
    status: str
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "baseUrl": self.base_url,
            "apiKeyMask": self.api_key_mask,
            "status": self.status,
            "createdAt": self.created_at.isoformat(),
        }


@dataclass(frozen=True)
class ModelConfigRecord:
    id: str
    name: str
    provider_id: str
    model_name: str
    temperature: float
    max_tokens: int
    status: str
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "providerId": self.provider_id,
            "modelName": self.model_name,
            "temperature": self.temperature,
            "maxTokens": self.max_tokens,
            "status": self.status,
            "createdAt": self.created_at.isoformat(),
        }


class ModelProvidersRepository(Repository):
    async def create(
        self,
        *,
        provider_id: str,
        name: str,
        kind: str,
        base_url: str,
        api_key_ciphertext: bytes | None,
        api_key_mask: str | None,
        created_by: str,
    ) -> ProviderRecord:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO model.providers
                  (id, name, kind, base_url, api_key_ciphertext, api_key_mask, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id, name, kind, base_url, api_key_mask, status, created_at
                """,
                [
                    provider_id,
                    name,
                    kind,
                    base_url,
                    api_key_ciphertext,
                    api_key_mask,
                    created_by,
                ],
            )
            row = await cur.fetchone()
        assert row is not None
        return _provider(row)

    async def list_all(self) -> list[ProviderRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, name, kind, base_url, api_key_mask, status, created_at
                  FROM model.providers
                 ORDER BY created_at, id
                """
            )
            rows = await cur.fetchall()
        return [_provider(row) for row in rows]

    async def find_active(self, provider_id: str) -> ProviderRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, name, kind, base_url, api_key_mask, status, created_at
                  FROM model.providers
                 WHERE id = %s AND status = 'active'
                """,
                [provider_id],
            )
            row = await cur.fetchone()
        return None if row is None else _provider(row)


class ModelConfigsRepository(Repository):
    async def create(
        self,
        *,
        config_id: str,
        name: str,
        provider_id: str,
        model_name: str,
        temperature: float,
        max_tokens: int,
        created_by: str,
    ) -> ModelConfigRecord:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO model.configs
                  (id, name, provider_id, model_name, temperature, max_tokens, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id, name, provider_id, model_name, temperature,
                          max_tokens, status, created_at
                """,
                [
                    config_id,
                    name,
                    provider_id,
                    model_name,
                    temperature,
                    max_tokens,
                    created_by,
                ],
            )
            row = await cur.fetchone()
        assert row is not None
        return _config(row)

    async def list_all(self) -> list[ModelConfigRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, name, provider_id, model_name, temperature,
                       max_tokens, status, created_at
                  FROM model.configs
                 ORDER BY created_at, id
                """
            )
            rows = await cur.fetchall()
        return [_config(row) for row in rows]


def _provider(row: dict[str, Any]) -> ProviderRecord:
    return ProviderRecord(
        id=str(row["id"]),
        name=str(row["name"]),
        kind=str(row["kind"]),
        base_url=str(row["base_url"]),
        api_key_mask=None if row["api_key_mask"] is None else str(row["api_key_mask"]),
        status=str(row["status"]),
        created_at=row["created_at"],
    )


def _config(row: dict[str, Any]) -> ModelConfigRecord:
    return ModelConfigRecord(
        id=str(row["id"]),
        name=str(row["name"]),
        provider_id=str(row["provider_id"]),
        model_name=str(row["model_name"]),
        temperature=float(row["temperature"]),
        max_tokens=int(row["max_tokens"]),
        status=str(row["status"]),
        created_at=row["created_at"],
    )
