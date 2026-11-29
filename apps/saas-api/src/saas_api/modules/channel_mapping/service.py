from __future__ import annotations

from collections.abc import Callable
from typing import Any

from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.errors import AppError
from ...common.logging import JsonLogger
from ...common.request_context import current_context
from ...database.transaction import tenant_context
from ..agent_management.repositories import AgentsRepository
from ..auth.principal import AuthenticatedUser
from ..tenant.repositories import WorkspacesRepository
from .chatwoot import ChatwootClient, ChatwootError
from .dto import CreateChannelRequest, UpdateChannelRequest
from .provisioning import ProvisioningError, ProvisioningService
from .repositories import ChannelsRepository, MappingsRepository
from .secrets import SecretStore, SecretStoreError
from .token import resolve_platform_token

ClientFactory = Callable[[], ChatwootClient]


class ChannelService:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        client_factory: ClientFactory | None = None,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._client_factory = client_factory
        self._secret_store = self._build_secret_store()

    def _build_secret_store(self) -> SecretStore | None:
        try:
            return SecretStore.from_config(self._settings.secret_encryption_key)
        except SecretStoreError as exc:
            raise AppError(503, "SYS_DEPENDENCY_UNAVAILABLE", str(exc)) from exc

    async def list_channels(
        self, principal: AuthenticatedUser, workspace_id: str
    ) -> dict[str, Any]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            mapping = await MappingsRepository(conn).find_by_workspace(workspace_id)
            channels = await ChannelsRepository(conn).list_for_workspace(workspace_id)
        return {
            "mapping": None if mapping is None else mapping.to_dict(),
            "channels": [channel.to_dict() for channel in channels],
        }

    async def create_channel(
        self,
        principal: AuthenticatedUser,
        workspace_id: str,
        body: CreateChannelRequest,
    ) -> dict[str, Any]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            existing = await MappingsRepository(conn).find_by_workspace(workspace_id)

        if body.mode == "register":
            await self._register(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                existing=existing,
                account_id=body.account_id,
                inbox_id=body.inbox_id,
                display_name=body.display_name,
            )
        else:
            await self._provision(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                existing=existing,
                inbox_name=body.inbox_name,
                display_name=body.display_name,
            )

        return await self.list_channels(principal, workspace_id)

    async def update_channel(
        self,
        principal: AuthenticatedUser,
        channel_id: str,
        body: UpdateChannelRequest,
    ) -> dict[str, Any]:
        async with tenant_context(self._pool, principal.tenant_id) as conn:
            channel = await ChannelsRepository(conn).find_by_id(channel_id)
        if channel is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "channel not found")
        if principal.scope == "tenant" and channel.tenant_id != principal.tenant_id:
            raise AppError(404, "RESOURCE_NOT_FOUND", "channel not found")

        bind_agent = "default_agent_id" in body.model_fields_set
        async with tenant_context(self._pool, channel.tenant_id) as conn:
            repo = ChannelsRepository(conn)
            if body.display_name is not None or body.status is not None:
                await repo.update(
                    channel_id, display_name=body.display_name, status=body.status
                )
            if bind_agent:
                await self._assert_bindable_agent(conn, channel, body.default_agent_id)
                updated = await repo.set_default_agent(
                    channel_id,
                    None if body.default_agent_id is None else str(body.default_agent_id),
                )
            else:
                updated = await repo.find_by_id(channel_id)
        if updated is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "channel not found")
        return updated.to_dict()

    async def _assert_bindable_agent(self, conn: Any, channel: Any, agent_id: Any) -> None:
        if agent_id is None:
            return
        agent = await AgentsRepository(conn).find_by_id(str(agent_id))
        if agent is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "agent not found")
        if agent.workspace_id != channel.workspace_id:
            raise AppError(400, "PARAM_INVALID", "agent belongs to another workspace")
        if agent.status != "active":
            raise AppError(409, "RESOURCE_CONFLICT", "agent is archived")
        if agent.active_version_id is None:
            raise AppError(400, "PARAM_INVALID", "agent has no published version")

    # --- 内部 -----------------------------------------------------------------

    async def _tenant_of(self, principal: AuthenticatedUser, workspace_id: str) -> str:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            workspace = await WorkspacesRepository(conn).find_by_id(workspace_id)
        if workspace is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "workspace not found")
        return workspace.tenant_id

    async def _provision(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        existing: Any,
        inbox_name: str | None,
        display_name: str | None,
    ) -> str:
        if existing is not None and existing.status == "active":
            raise AppError(409, "RESOURCE_CONFLICT", "workspace already has a channel mapping")

        async with tenant_context(self._pool, tenant_id) as conn:
            mapping_id = await MappingsRepository(conn).create(
                tenant_id=tenant_id, workspace_id=workspace_id
            )

        provisioner = ProvisioningService(
            self._pool,
            self._settings,
            self._logger,
            secret_store=self._secret_store,
            client_factory=self._client_factory,
        )
        context = current_context()
        try:
            await provisioner.provision(
                mapping_id,
                trace_id=context.trace_id if context else "",
                inbox_name=inbox_name,
                display_name=display_name,
            )
        except (ChatwootError, ProvisioningError) as exc:
            mapping = await self._mapping(tenant_id, mapping_id)
            details = {
                "mappingId": mapping_id,
                "status": None if mapping is None else mapping.status,
                "failedStep": None if mapping is None else mapping.failed_step,
            }
            if mapping is not None and mapping.status == "unavailable":
                details["nextAction"] = "register"
                raise AppError(
                    503,
                    "SYS_DEPENDENCY_UNAVAILABLE",
                    "Chatwoot platform API unavailable; register an existing account instead",
                    details,
                ) from exc
            raise AppError(
                503, "SYS_DEPENDENCY_UNAVAILABLE", "channel provisioning failed", details
            ) from exc
        return mapping_id

    async def _register(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        existing: Any,
        account_id: str | None,
        inbox_id: str | None,
        display_name: str | None,
    ) -> str:
        if not account_id or not inbox_id:
            raise AppError(
                400,
                "PARAM_INVALID",
                "account_id and inbox_id are required for register mode",
            )
        if existing is not None:
            if existing.account_id not in (None, account_id):
                raise AppError(
                    409, "RESOURCE_CONFLICT", "workspace already bound to another account"
                )
            if existing.status == "active":
                raise AppError(
                    409, "RESOURCE_CONFLICT", "workspace already has a channel mapping"
                )

        client = await self._make_client(
            tenant_id=tenant_id, workspace_id=workspace_id
        )
        try:
            account = await client.find_account_by_id(account_id)
        except ChatwootError as exc:
            raise AppError(
                503, "SYS_DEPENDENCY_UNAVAILABLE", "Chatwoot is unreachable", {"kind": exc.kind}
            ) from exc
        finally:
            await client.aclose()
        if account is None:
            raise AppError(
                400,
                "PARAM_INVALID",
                "account not found in Chatwoot",
                {"field": "account_id"},
            )

        async with tenant_context(self._pool, tenant_id) as conn:
            mappings = MappingsRepository(conn)
            mapping_id = (
                existing.id
                if existing is not None
                else await mappings.create(tenant_id=tenant_id, workspace_id=workspace_id)
            )
            await mappings.bind_account(mapping_id, status="active", account_id=account_id)
            created = await ChannelsRepository(conn).create(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                inbox_id=inbox_id,
                display_name=display_name,
            )
        if created is None:
            raise AppError(409, "RESOURCE_CONFLICT", "inbox already mapped")
        return mapping_id

    async def _make_client(
        self, *, tenant_id: str = "", workspace_id: str = ""
    ) -> ChatwootClient:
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
            tenant_id=tenant_id,
            workspace_id=workspace_id,
        )

    async def _mapping(self, tenant_id: str, mapping_id: str) -> Any:
        async with tenant_context(self._pool, tenant_id) as conn:
            return await MappingsRepository(conn).find_by_id(mapping_id)
