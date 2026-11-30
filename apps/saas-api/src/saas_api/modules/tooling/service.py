from __future__ import annotations

from typing import Any
from uuid import uuid4

from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.cursor import decode_cursor, encode_cursor
from ...common.errors import AppError
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..audit.service import AuditService
from ..auth.principal import AuthenticatedUser
from ..channel_mapping.secrets import SecretStore, SecretStoreError
from ..tenant.repositories import WorkspacesRepository
from .dto import CreateCredentialRequest, CreateToolVersionRequest, ToolTestRequest
from .executor import ToolExecutor
from .model import ToolDefinitionError, checksum, validate_url_template
from .repositories import (
    ApprovalsRepository,
    CredentialsRepository,
    ExecutionsRepository,
    ToolRecord,
    ToolsRepository,
    ToolVersionsRepository,
)
from .schema import ToolSchemaError, check_schema


class ToolingService:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        secret_store: SecretStore | None = None,
        executor: ToolExecutor | None = None,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._secret_store = secret_store
        self._executor = executor
        self._audit = AuditService(pool, logger)

    # --- 工具与版本 -----------------------------------------------------------

    async def list_tools(
        self, principal: AuthenticatedUser, workspace_id: str
    ) -> list[dict[str, Any]]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            tools = await ToolsRepository(conn).list_for_workspace(workspace_id)
        return [tool.to_dict() for tool in tools]

    async def list_versions(
        self, principal: AuthenticatedUser, tool_id: str
    ) -> list[dict[str, Any]]:
        tool = await self._load_tool(principal, tool_id)
        async with tenant_context(self._pool, tool.tenant_id) as conn:
            versions = await ToolsRepository(conn).list_versions(tool.id)
        return [version.to_dict() for version in versions]

    async def list_executions(
        self,
        principal: AuthenticatedUser,
        tool_id: str,
        *,
        limit: int,
        cursor: str | None,
        state: str | None,
    ) -> dict[str, Any]:
        if limit < 1 or limit > 100:
            raise AppError(400, "PARAM_INVALID", "limit must be between 1 and 100")
        tool = await self._load_tool(principal, tool_id)
        async with tenant_context(self._pool, tool.tenant_id) as conn:
            rows = await ExecutionsRepository(conn).list_for_tool(
                tool_id=tool.id,
                limit=limit,
                cursor=decode_cursor(cursor) if cursor else None,
                state=state,
            )
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            next_cursor = encode_cursor(items[-1].created_at, items[-1].id)
        return {
            "items": [execution.to_dict() for execution in items],
            "next_cursor": next_cursor,
        }

    async def create_tool(
        self,
        principal: AuthenticatedUser,
        workspace_id: str,
        *,
        name: str,
        description: str | None,
    ) -> dict[str, Any]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            repo = ToolsRepository(conn)
            if await repo.find_by_name(workspace_id, name) is not None:
                raise AppError(409, "RESOURCE_CONFLICT", "tool name exists")
            tool = await repo.create(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                name=name,
                description=description,
                created_by=principal.user_id,
            )
        return tool.to_dict()

    async def create_version(
        self,
        principal: AuthenticatedUser,
        tool_id: str,
        body: CreateToolVersionRequest,
    ) -> dict[str, Any]:
        tool = await self._load_tool(principal, tool_id)
        try:
            validate_url_template(body.url_template)
            request_schema = check_schema(body.request_schema, label="request_schema")
            response_schema = check_schema(body.response_schema, label="response_schema")
            for label, schema in (
                ("request_schema", request_schema),
                ("response_schema", response_schema),
            ):
                if schema.get("type") != "object":
                    raise ToolDefinitionError(f"{label} must declare type=object")
            properties = request_schema.get("properties") or {}
            if body.ownership_required and not body.resource_param:
                raise ToolDefinitionError(
                    "resource_param is required when ownership is required"
                )
            if body.resource_param and body.resource_param not in properties:
                raise ToolDefinitionError(
                    "resource_param must be a property of request_schema"
                )
            retry_policy = _normalize_retry_policy(body.retry_policy)
            response_fields = _normalize_fields(body.response_fields)
        except (ToolDefinitionError, ToolSchemaError) as exc:
            raise AppError(400, "PARAM_INVALID", str(exc)) from exc

        payload = {
            "method": body.method,
            "url_template": body.url_template,
            "request_schema": request_schema,
            "response_schema": response_schema,
            "response_fields": response_fields,
            "risk_level": body.risk_level,
            "identity_level": body.identity_level,
            "ownership_required": body.ownership_required,
            "resource_param": body.resource_param,
            "timeout_ms": body.timeout_ms,
            "retry_policy": retry_policy,
        }
        async with tenant_context(self._pool, tool.tenant_id) as conn:
            version = await ToolVersionsRepository(conn).create(
                tool_id=tool.id,
                tenant_id=tool.tenant_id,
                workspace_id=tool.workspace_id,
                method=body.method,
                url_template=body.url_template,
                request_schema=request_schema,
                response_schema=response_schema,
                response_fields=response_fields,
                risk_level=body.risk_level,
                identity_level=body.identity_level,
                ownership_required=body.ownership_required,
                resource_param=body.resource_param,
                timeout_ms=body.timeout_ms,
                retry_policy=retry_policy,
                checksum=checksum(payload),
                created_by=principal.user_id,
            )
        return version.to_dict()

    # --- 审批 -----------------------------------------------------------------

    async def list_approvals(
        self, principal: AuthenticatedUser, workspace_id: str
    ) -> list[dict[str, Any]]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            approvals = await ApprovalsRepository(conn).list_pending(workspace_id)
        return [approval.to_dict() for approval in approvals]

    async def approve_execution(
        self, principal: AuthenticatedUser, execution_id: str, note: str | None
    ) -> dict[str, Any]:
        execution = await self._execution_for(principal, execution_id)
        async with tenant_context(self._pool, execution.tenant_id) as conn:
            approval = await ApprovalsRepository(conn).decide(
                execution.id,
                state="approved",
                decided_by=principal.user_id,
                note=note,
            )
        if approval is None:
            raise AppError(409, "RESOURCE_CONFLICT", "approval is not pending")
        try:
            outcome = await self._executor_for().resume(
                tenant_id=execution.tenant_id, execution_id=execution.id
            )
        except RuntimeError as exc:
            raise AppError(409, "RESOURCE_CONFLICT", str(exc)) from exc
        if not outcome.success:
            raise AppError(
                outcome.status,
                outcome.error_code or "SYS_DEPENDENCY_UNAVAILABLE",
                outcome.message or "tool execution failed",
            )
        return {
            "executionId": execution.id,
            "state": None if outcome.execution is None else outcome.execution.state,
            "result": None if outcome.result is None else outcome.result.get("result"),
        }

    async def reject_execution(
        self, principal: AuthenticatedUser, execution_id: str, reason: str
    ) -> dict[str, Any]:
        execution = await self._execution_for(principal, execution_id)
        async with tenant_context(self._pool, execution.tenant_id) as conn:
            repo = ApprovalsRepository(conn)
            approval = await repo.decide(
                execution.id,
                state="rejected",
                decided_by=principal.user_id,
                note=reason,
            )
            if approval is None:
                raise AppError(409, "RESOURCE_CONFLICT", "approval is not pending")
            updated = await ExecutionsRepository(conn).mark_state(
                execution.id,
                "DENIED",
                step=7,
                deny_code="CONFIRMATION_REQUIRED",
                finished=True,
            )
        await self._audit.record(
            actor_type="user",
            actor_id=principal.user_id,
            action="tool.approval.reject",
            resource_type="tool_execution",
            decision="deny",
            tenant_id=execution.tenant_id,
            details={"executionId": execution.id, "reason": reason},
        )
        return {
            "executionId": execution.id,
            "state": None if updated is None else updated.state,
        }

    # --- 测试 -----------------------------------------------------------------

    async def test_tool(
        self,
        principal: AuthenticatedUser,
        tool_id: str,
        body: ToolTestRequest,
    ) -> dict[str, Any]:
        tool = await self._load_tool(principal, tool_id)
        async with tenant_context(self._pool, tool.tenant_id) as conn:
            version = await ToolVersionsRepository(conn).latest(tool.id)
        if version is None:
            raise AppError(400, "PARAM_INVALID", "tool has no version to test")

        executor = self._executor or ToolExecutor(
            self._pool,
            self._settings,
            self._logger,
            secret_store=self._secret_store,
        )
        outcome = await executor.execute(
            tenant_id=tool.tenant_id,
            workspace_id=tool.workspace_id,
            agent_version_id="",
            autonomy="A0",
            tool_version_id=version.id,
            params=body.params,
            business_action_ref=f"{body.business_action_ref}:{uuid4()}",
            trace_id=None,
            is_test=True,
        )
        if not outcome.success:
            raise AppError(
                outcome.status,
                outcome.error_code or "SYS_DEPENDENCY_UNAVAILABLE",
                outcome.message or "tool test failed",
            )
        return {
            "executionId": None if outcome.execution is None else outcome.execution.id,
            "state": None if outcome.execution is None else outcome.execution.state,
            "result": None if outcome.result is None else outcome.result.get("result"),
        }

    # --- 凭证 -----------------------------------------------------------------

    async def create_credential(
        self,
        principal: AuthenticatedUser,
        tool_id: str,
        body: CreateCredentialRequest,
    ) -> dict[str, Any]:
        tool = await self._load_tool(principal, tool_id)
        allowed_host = _normalize_host(body.allowed_host)
        store = self._store()
        credential_id = str(uuid4())
        ciphertext = store.encrypt(
            scope="tool_credential", ref_key=credential_id, plaintext=body.secret
        )
        async with tenant_context(self._pool, tool.tenant_id) as conn:
            repo = CredentialsRepository(conn)
            existing = await repo.find_active(tool.id)
            if existing is not None:
                await repo.mark_rotating(existing.id)
            credential = await repo.create(
                credential_id=credential_id,
                tool_id=tool.id,
                tenant_id=tool.tenant_id,
                workspace_id=tool.workspace_id,
                ciphertext=ciphertext,
                mask=_mask(body.secret),
                header_name=body.header_name.strip(),
                header_prefix=body.header_prefix,
                allowed_host=allowed_host,
                rotated_from=None if existing is None else existing.id,
                created_by=principal.user_id,
            )
        return credential.to_dict()

    async def list_credentials(
        self, principal: AuthenticatedUser, tool_id: str
    ) -> list[dict[str, Any]]:
        tool = await self._load_tool(principal, tool_id)
        async with tenant_context(self._pool, tool.tenant_id) as conn:
            credentials = await CredentialsRepository(conn).list_for_tool(tool.id)
        return [credential.to_dict() for credential in credentials]

    async def revoke_credential(
        self, principal: AuthenticatedUser, tool_id: str, credential_id: str
    ) -> None:
        tool = await self._load_tool(principal, tool_id)
        async with tenant_context(self._pool, tool.tenant_id) as conn:
            repo = CredentialsRepository(conn)
            credential = await repo.find_by_id(credential_id)
            if credential is None or credential.tool_id != tool.id:
                raise AppError(404, "RESOURCE_NOT_FOUND", "credential not found")
            await repo.revoke(credential.id)

    # --- 内部 -----------------------------------------------------------------

    def _store(self) -> SecretStore:
        if self._secret_store is None:
            try:
                self._secret_store = SecretStore.from_config(
                    self._settings.secret_encryption_key
                )
            except SecretStoreError as exc:
                raise AppError(503, "SYS_DEPENDENCY_UNAVAILABLE", str(exc)) from exc
        if self._secret_store is None:
            raise AppError(
                503, "SYS_DEPENDENCY_UNAVAILABLE", "SECRET_ENCRYPTION_KEY is not configured"
            )
        return self._secret_store

    async def _execution_for(
        self, principal: AuthenticatedUser, execution_id: str
    ) -> Any:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            execution = await ExecutionsRepository(conn).find_by_id(execution_id)
        if execution is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "execution not found")
        return execution

    def _executor_for(self) -> ToolExecutor:
        if self._executor is None:
            self._executor = ToolExecutor(
                self._pool,
                self._settings,
                self._logger,
                secret_store=self._secret_store,
            )
        return self._executor

    async def _tenant_of(self, principal: AuthenticatedUser, workspace_id: str) -> str:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            workspace = await WorkspacesRepository(conn).find_by_id(workspace_id)
        if workspace is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "workspace not found")
        return workspace.tenant_id

    async def _load_tool(
        self, principal: AuthenticatedUser, tool_id: str
    ) -> ToolRecord:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            tool = await ToolsRepository(conn).find_by_id(tool_id)
        if tool is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "tool not found")
        return tool


def _normalize_retry_policy(raw: dict[str, Any]) -> dict[str, int]:
    attempts = raw.get("max_attempts", 1)
    backoff = raw.get("backoff_ms", 0)
    if not isinstance(attempts, int) or not 1 <= attempts <= 3:
        raise ToolDefinitionError("retry_policy.max_attempts must be between 1 and 3")
    if not isinstance(backoff, int) or not 0 <= backoff <= 5000:
        raise ToolDefinitionError("retry_policy.backoff_ms must be between 0 and 5000")
    return {"max_attempts": attempts, "backoff_ms": backoff}


def _normalize_fields(fields: list[str]) -> list[str]:
    cleaned: list[str] = []
    for field in fields:
        if not isinstance(field, str) or not field.strip():
            raise ToolDefinitionError("response_fields must be non-empty strings")
        if field not in cleaned:
            cleaned.append(field.strip())
    return cleaned


def _normalize_host(raw: str) -> str:
    host = raw.strip().lower()
    if (
        not host
        or "/" in host
        or ":" in host
        or "@" in host
        or not all(char.isalnum() or char in ".-" for char in host)
    ):
        raise AppError(400, "PARAM_INVALID", "allowed_host must be a bare hostname")
    return host


def _mask(secret: str) -> str:
    tail = secret[-4:] if len(secret) > 4 else ""
    return "****" + tail


__all__ = ["ToolRecord", "ToolingService"]
