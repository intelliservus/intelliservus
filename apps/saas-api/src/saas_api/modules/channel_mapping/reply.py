from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from .chatwoot import ChatwootClient, ChatwootError
from .repositories import SecretsRepository
from .secrets import SecretStore, SecretStoreError
from .token import resolve_platform_token

AI_DRAFT_LABEL = "ai-draft"
ACCOUNT_USER_SCOPE = "chatwoot_account_user"

ClientFactory = Callable[[], ChatwootClient]


@dataclass(frozen=True)
class SendResult:
    ok: bool
    external_id: str | None = None
    error_kind: str | None = None
    error_message: str | None = None

    @property
    def retryable(self) -> bool:
        return self.error_kind == "transient"


@dataclass(frozen=True)
class ConversationTarget:
    conversation_id: str
    external_id: str
    workspace_id: str
    account_id: str
    user_id: str | None
    channel_id: str | None


class ReplySender:
    """AI 回复发送器：平台用户身份、统一出站与 Chatwoot 标签同步。"""

    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        secret_store: SecretStore | None = None,
        client_factory: ClientFactory | None = None,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._secret_store = secret_store
        self._client_factory = client_factory

    async def send(
        self, *, tenant_id: str, conversation_id: str, content: str
    ) -> SendResult:
        try:
            target, client, token = await self._prepare(tenant_id, conversation_id, "reply")
        except ChatwootError as exc:
            return SendResult(False, error_kind=exc.kind, error_message=str(exc))
        try:
            data = await client.send_message(
                account_id=target.account_id,
                conversation_id=target.external_id,
                content=content,
                token=token,
            )
        except ChatwootError as exc:
            return SendResult(False, error_kind=exc.kind, error_message=str(exc))
        finally:
            await client.aclose()
        external_id = data.get("id")
        return SendResult(True, external_id=None if external_id is None else str(external_id))

    async def sync_draft_note(
        self, *, tenant_id: str, conversation_id: str, content: str
    ) -> str | None:
        try:
            target, client, token = await self._prepare(
                tenant_id, conversation_id, "draft_note"
            )
            note = await client.create_private_note(
                account_id=target.account_id,
                conversation_id=target.external_id,
                content=content,
                token=token,
            )
            await client.add_labels(
                account_id=target.account_id,
                conversation_id=target.external_id,
                labels=[AI_DRAFT_LABEL],
                token=token,
            )
        except ChatwootError as exc:
            self._logger.warn("AI_DRAFT_SYNC_FAILED", str(exc), conversation_id=conversation_id)
            return None
        finally:
            if "client" in locals():
                await client.aclose()
        note_id = note.get("id")
        return None if note_id is None else str(note_id)

    async def apply_handoff(
        self,
        *,
        tenant_id: str,
        conversation_id: str,
        summary: str,
        team_id: str | None,
        assignee_id: str | None,
    ) -> None:
        target, client, token = await self._prepare(tenant_id, conversation_id, "handoff")
        try:
            await client.add_labels(
                account_id=target.account_id,
                conversation_id=target.external_id,
                labels=["ai-handoff"],
                token=token,
            )
            await client.toggle_status(
                account_id=target.account_id,
                conversation_id=target.external_id,
                status="open",
                token=token,
            )
            await client.create_private_note(
                account_id=target.account_id,
                conversation_id=target.external_id,
                content=summary,
                token=token,
            )
            if team_id is not None or assignee_id is not None:
                await client.assign_conversation(
                    account_id=target.account_id,
                    conversation_id=target.external_id,
                    assignee_id=assignee_id,
                    team_id=team_id,
                    token=token,
                )
        finally:
            await client.aclose()

    async def clear_draft_label(self, *, tenant_id: str, conversation_id: str) -> None:
        try:
            target, client, token = await self._prepare(
                tenant_id, conversation_id, "labels"
            )
            await client.remove_labels(
                account_id=target.account_id,
                conversation_id=target.external_id,
                labels=[AI_DRAFT_LABEL],
                token=token,
            )
        except ChatwootError as exc:
            self._logger.warn("AI_DRAFT_LABEL_FAILED", str(exc), conversation_id=conversation_id)

    async def _prepare(
        self, tenant_id: str, conversation_id: str, action: str
    ) -> tuple[ConversationTarget, ChatwootClient, str]:
        target = await self._target(tenant_id, conversation_id)
        client = await self._make_client()
        token = await self._account_token(client, target)
        return target, client, token

    async def _target(self, tenant_id: str, conversation_id: str) -> ConversationTarget:
        async with tenant_context(self._pool, tenant_id) as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT c.id, c.external_id, c.workspace_id, c.channel_id,
                           m.account_id, m.provisioning_state
                      FROM support.conversations c
                      LEFT JOIN support.chatwoot_mappings m
                        ON m.workspace_id = c.workspace_id
                     WHERE c.id = %s
                    """,
                    [conversation_id],
                )
                row = await cur.fetchone()
        if row is None or row["account_id"] is None:
            raise ChatwootError("invalid", "conversation has no chatwoot account")
        state = dict(row["provisioning_state"] or {})
        return ConversationTarget(
            conversation_id=str(row["id"]),
            external_id=str(row["external_id"]),
            workspace_id=str(row["workspace_id"]),
            account_id=str(row["account_id"]),
            user_id=None if state.get("user_id") is None else str(state["user_id"]),
            channel_id=None if row["channel_id"] is None else str(row["channel_id"]),
        )

    async def _account_token(
        self, client: ChatwootClient, target: ConversationTarget
    ) -> str:
        store = self._secret_store
        if store is None:
            try:
                store = SecretStore.from_config(self._settings.secret_encryption_key)
            except SecretStoreError as exc:
                raise ChatwootError("invalid", "secret store unavailable") from exc
            self._secret_store = store
        if store is not None:
            async with tenant_context(self._pool, None) as conn:
                record = await SecretsRepository(conn).get(
                    ACCOUNT_USER_SCOPE, target.account_id
                )
            if record is not None:
                try:
                    return store.decrypt(
                        scope=ACCOUNT_USER_SCOPE,
                        ref_key=target.account_id,
                        ciphertext=record.ciphertext,
                    )
                except SecretStoreError:
                    self._logger.warn(
                        "ACCOUNT_TOKEN_DECRYPT_FAILED", target.account_id
                    )
        if target.user_id is None:
            raise ChatwootError("invalid", "no account user token available")
        return await client.issue_user_token(target.user_id)

    async def _make_client(self) -> ChatwootClient:
        if self._client_factory is not None:
            return self._client_factory()
        token = await resolve_platform_token(
            self._pool, self._secret_store, self._settings
        )
        return ChatwootClient(
            self._settings.chatwoot_base_url,
            token,
            pool=self._pool,
            logger=self._logger,
        )
