from __future__ import annotations

from typing import Any

from psycopg_pool import AsyncConnectionPool

from ...common.errors import AppError
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..audit.service import AuditService
from ..auth.principal import AuthenticatedUser
from ..knowledge.repositories import KnowledgeBaseVersionsRepository
from ..tenant.repositories import WorkspacesRepository
from ..tooling.bindings import record_bindings, resolve_bindings
from .dto import CreateAgentRequest, UpdateAgentRequest
from .repositories import (
    AgentRecord,
    AgentsRepository,
    AgentVersionsRepository,
)
from .snapshot import (
    SnapshotError,
    checksum,
    checksum_matches,
    default_snapshot,
    normalize,
)


class AgentService:
    def __init__(self, pool: AsyncConnectionPool, logger: JsonLogger) -> None:
        self._pool = pool
        self._logger = logger
        self._audit = AuditService(pool, logger)

    async def list_agents(
        self, principal: AuthenticatedUser, workspace_id: str
    ) -> list[dict[str, Any]]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            agents = await AgentsRepository(conn).list_for_workspace(workspace_id)
        return [agent.to_dict() for agent in agents]

    async def create_agent(
        self, principal: AuthenticatedUser, workspace_id: str, body: CreateAgentRequest
    ) -> dict[str, Any]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            repo = AgentsRepository(conn)
            if await repo.find_by_name(workspace_id, body.name) is not None:
                raise AppError(409, "RESOURCE_CONFLICT", "agent name already exists")
            agent = await repo.create(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                name=body.name,
                draft_snapshot=default_snapshot(),
            )
        await self._record(principal, "agent.create", tenant_id, {"agentId": agent.id})
        return agent.to_dict()

    async def get_agent(
        self, principal: AuthenticatedUser, agent_id: str
    ) -> dict[str, Any]:
        agent = await self._load_agent(principal, agent_id)
        return agent.to_dict()

    async def update_agent(
        self, principal: AuthenticatedUser, agent_id: str, body: UpdateAgentRequest
    ) -> dict[str, Any]:
        agent = await self._load_agent(principal, agent_id)
        changes = body.model_dump(exclude_unset=True, mode="json")
        status = changes.pop("status", None)

        if changes:
            try:
                draft = normalize({**agent.draft_snapshot, **changes})
            except SnapshotError as exc:
                raise AppError(400, "PARAM_INVALID", str(exc)) from exc
            async with tenant_context(self._pool, agent.tenant_id) as conn:
                await AgentsRepository(conn).update_draft(agent.id, draft)

        if status is not None:
            async with tenant_context(self._pool, agent.tenant_id) as conn:
                await AgentsRepository(conn).set_status(agent.id, status)

        refreshed = await self._load_agent(principal, agent_id)
        await self._record(
            principal,
            "agent.update",
            agent.tenant_id,
            {"agentId": agent.id, "fields": sorted(changes)},
        )
        return refreshed.to_dict()

    async def create_version(
        self, principal: AuthenticatedUser, agent_id: str
    ) -> dict[str, Any]:
        agent = await self._load_agent(principal, agent_id)
        self._require_active(agent)

        async with tenant_context(self._pool, agent.tenant_id) as conn:
            repo = AgentsRepository(conn)
            locked = await repo.lock(agent.id)
            if locked is None:
                raise AppError(404, "RESOURCE_NOT_FOUND", "agent not found")
            instructions = str(locked.draft_snapshot.get("instructions") or "").strip()
            if not instructions:
                raise AppError(
                    400, "PARAM_INVALID", "instructions must be set before creating a version"
                )
            try:
                snapshot = normalize(locked.draft_snapshot)
            except SnapshotError as exc:
                raise AppError(400, "PARAM_INVALID", str(exc)) from exc
            kb_version_id = snapshot.get("knowledge_base_version_id")
            if kb_version_id:
                kb_version = await KnowledgeBaseVersionsRepository(conn).find_snapshot(
                    str(kb_version_id)
                )
                if kb_version is None or kb_version["workspaceId"] != locked.workspace_id:
                    raise AppError(
                        400, "PARAM_INVALID", "knowledge base version is not published here"
                    )
            tool_version_ids = snapshot.get("tool_version_ids") or []
            try:
                bindings = await resolve_bindings(
                    conn,
                    workspace_id=locked.workspace_id,
                    tool_version_ids=[str(item) for item in tool_version_ids],
                )
            except ValueError as exc:
                raise AppError(400, "PARAM_INVALID", str(exc)) from exc
            versions = AgentVersionsRepository(conn)
            version = await versions.create(
                agent_id=locked.id,
                tenant_id=locked.tenant_id,
                workspace_id=locked.workspace_id,
                version_no=await versions.max_version_no(locked.id) + 1,
                snapshot=snapshot,
                checksum=checksum(snapshot),
                created_by=principal.user_id,
            )
            await record_bindings(
                conn,
                agent_version_id=version.id,
                tenant_id=locked.tenant_id,
                workspace_id=locked.workspace_id,
                bindings=bindings,
            )

        await self._record(
            principal,
            "agent.version.create",
            agent.tenant_id,
            {"agentId": agent.id, "versionNo": version.version_no},
        )
        return version.to_dict()

    async def list_versions(
        self, principal: AuthenticatedUser, agent_id: str
    ) -> list[dict[str, Any]]:
        agent = await self._load_agent(principal, agent_id)
        async with tenant_context(self._pool, agent.tenant_id) as conn:
            versions = await AgentVersionsRepository(conn).list_for_agent(agent.id)
        return [
            {**version.to_dict(), "active": version.id == agent.active_version_id}
            for version in versions
        ]

    async def publish(
        self, principal: AuthenticatedUser, agent_id: str, version_id: str
    ) -> dict[str, Any]:
        return await self._switch_version(
            principal, agent_id, version_id, action="agent.publish"
        )

    async def rollback(
        self, principal: AuthenticatedUser, agent_id: str, version_id: str
    ) -> dict[str, Any]:
        return await self._switch_version(
            principal, agent_id, version_id, action="agent.rollback"
        )

    async def _switch_version(
        self,
        principal: AuthenticatedUser,
        agent_id: str,
        version_id: str,
        *,
        action: str,
    ) -> dict[str, Any]:
        agent = await self._load_agent(principal, agent_id)
        self._require_active(agent)

        async with tenant_context(self._pool, agent.tenant_id) as conn:
            version = await AgentVersionsRepository(conn).find_by_id(version_id)
            if version is None or version.agent_id != agent.id:
                raise AppError(400, "PARAM_INVALID", "version does not belong to this agent")
            if not checksum_matches(version.snapshot, version.checksum):
                raise AppError(409, "RESOURCE_CONFLICT", "version snapshot is corrupted")
            await AgentsRepository(conn).set_active_version(agent.id, version.id)

        await self._record(
            principal,
            action,
            agent.tenant_id,
            {"agentId": agent.id, "versionId": version.id, "versionNo": version.version_no},
        )
        refreshed = await self._load_agent(principal, agent_id)
        return {"agent": refreshed.to_dict(), "version": version.to_dict()}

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

    async def _load_agent(
        self, principal: AuthenticatedUser, agent_id: str
    ) -> AgentRecord:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            agent = await AgentsRepository(conn).find_by_id(agent_id)
        if agent is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "agent not found")
        return agent

    @staticmethod
    def _require_active(agent: AgentRecord) -> None:
        if agent.status != "active":
            raise AppError(409, "RESOURCE_CONFLICT", "agent is archived")

    async def _record(
        self,
        principal: AuthenticatedUser,
        action: str,
        tenant_id: str,
        details: dict[str, Any],
    ) -> None:
        await self._audit.record(
            actor_type="user",
            actor_id=principal.user_id,
            action=action,
            resource_type="agent",
            decision="allow",
            tenant_id=tenant_id,
            details=details,
        )
