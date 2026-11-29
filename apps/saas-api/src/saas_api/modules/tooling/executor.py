from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..audit.service import AuditService
from ..channel_mapping.secrets import SecretStore, SecretStoreError
from ..identity.service import IdentityService
from ..outbound.connector import RestrictedHttpConnector
from ..outbound.gateway import (
    OutboundBlocked,
    OutboundGateway,
    OutboundRequest,
    OutboundTimeout,
)
from .chain import ChainResult, ValidationContext, evaluate
from .identity import IdentityCheck
from .model import MOCK, idempotency_key
from .repositories import (
    ApprovalsRepository,
    BindingRecord,
    BindingsRepository,
    CredentialsRepository,
    ExecutionRecord,
    ExecutionsRepository,
    ToolRecord,
    ToolsRepository,
    ToolVersionRecord,
    ToolVersionsRepository,
)
from .schema import validate_instance

SENSITIVE_KEY = re.compile(r"(password|secret|token|authorization|card|cvv)", re.IGNORECASE)


@dataclass(frozen=True)
class ToolCall:
    tool_version_id: str
    params: dict[str, Any]
    business_action_ref: str
    customer_ref: str | None = None
    resource_ref: str | None = None


@dataclass(frozen=True)
class ToolCallOutcome:
    success: bool
    execution: ExecutionRecord | None
    result: dict[str, Any] | None
    error_code: str | None = None
    message: str | None = None
    status: int = 200
    review_status: str | None = None


class ToolExecutor:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        identity: IdentityCheck | None = None,
        outbound: OutboundGateway | None = None,
        secret_store: SecretStore | None = None,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._identity = identity or IdentityService(pool, settings, logger)
        self._outbound = outbound or RestrictedHttpConnector(pool, logger)
        self._secret_store = secret_store
        self._audit = AuditService(pool, logger)

    async def execute(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        agent_version_id: str,
        autonomy: str,
        tool_version_id: str,
        params: dict[str, Any],
        business_action_ref: str,
        agent_run_id: str | None = None,
        conversation_id: str | None = None,
        trace_id: str | None = None,
        customer_ref: str | None = None,
        resource_ref: str | None = None,
        is_test: bool = False,
    ) -> ToolCallOutcome:
        key = idempotency_key(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            tool_version_id=tool_version_id,
            business_action_ref=business_action_ref,
            params=params,
        )
        async with tenant_context(self._pool, tenant_id) as conn:
            version = await ToolVersionsRepository(conn).find_by_id(tool_version_id)
            tool = (
                None if version is None else await ToolsRepository(conn).find_by_id(version.tool_id)
            )
            binding = await _binding_for(conn, agent_version_id, tool_version_id, is_test)
            existing = await ExecutionsRepository(conn).find_by_key(tool_version_id, key)

        context = ValidationContext(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            agent_version_id=agent_version_id,
            autonomy=autonomy,
            tool=tool,
            version=version,
            binding=binding,
            params=params,
            customer_ref=customer_ref,
            conversation_id=conversation_id,
            resource_ref=resource_ref,
            existing=existing,
        )
        result = await evaluate(context, identity=self._identity, outbound=self._outbound)
        if result.failure is not None:
            return await self._denied(
                context, result, key, agent_run_id, conversation_id, trace_id, is_test
            )
        if result.replay is not None:
            return _replay(result.replay)

        assert version is not None
        input_summary = _summary(params, business_action_ref)
        async with tenant_context(self._pool, tenant_id) as conn:
            claimed = await ExecutionsRepository(conn).insert_requested(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                agent_run_id=agent_run_id,
                conversation_id=conversation_id,
                tool_version_id=version.id,
                idempotency_key=key,
                input_summary=input_summary,
                trace_id=trace_id,
                is_test=is_test,
            )
            if claimed is None:
                current = await ExecutionsRepository(conn).find_by_key(version.id, key)
        if claimed is None:
            if current is not None and current.state not in {
                "REQUESTED",
                "VALIDATING",
                "AUTHORIZED",
                "EXECUTING",
                "NEEDS_CONFIRMATION",
            }:
                return _replay(current)
            return ToolCallOutcome(
                success=False,
                execution=current,
                result=None,
                error_code="IDEMPOTENCY_CONFLICT",
                message="execution with this key is in progress",
                status=409,
            )

        if result.mode == MOCK:
            return await self._mocked(claimed, version, params)

        return await self._send(
            claimed,
            context,
            result,
            tool,
            version,
            tenant_id,
            workspace_id,
            agent_run_id,
        )

    # --- 执行 -----------------------------------------------------------------

    async def _send(
        self,
        execution: ExecutionRecord,
        context: ValidationContext,
        result: ChainResult,
        tool: ToolRecord | None,
        version: ToolVersionRecord,
        tenant_id: str,
        workspace_id: str,
        agent_run_id: str | None,
    ) -> ToolCallOutcome:
        assert tool is not None and result.rendered_url is not None
        async with tenant_context(self._pool, tenant_id) as conn:
            credentials_repo = CredentialsRepository(conn)
            credential = await credentials_repo.find_for_execution(tool.id)
            revoked_only = credential is None and bool(
                await credentials_repo.list_for_tool(tool.id)
            )
        if revoked_only:
            return await self._failed(
                execution,
                tenant_id,
                "DENIED",
                "IDENTITY_CREDENTIAL_INVALID",
                "tool credential is revoked",
                403,
            )
        async with tenant_context(self._pool, tenant_id) as conn:
            repo = ExecutionsRepository(conn)
            await repo.mark_state(execution.id, "AUTHORIZED", step=10)
            await repo.mark_state(execution.id, "EXECUTING")

        headers: dict[str, str] = {"Content-Type": "application/json"}
        credential_id: str | None = None
        if credential is not None and _host_of(result.rendered_url) == credential.allowed_host:
            plaintext = await self._decrypt(credential.id, tenant_id)
            if plaintext is not None:
                headers[credential.header_name] = f"{credential.header_prefix}{plaintext}"
                credential_id = credential.id

        body = None
        if version.method in {"POST", "PUT", "PATCH"}:
            body = json.dumps(context.params, ensure_ascii=False).encode("utf-8")

        started = time.perf_counter()
        try:
            response = await self._outbound.send(
                OutboundRequest(
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                    method=version.method,
                    url=result.rendered_url,
                    headers=headers,
                    body=body,
                    timeout_ms=version.timeout_ms,
                    agent_run_id=agent_run_id,
                    execution_id=execution.id,
                )
            )
        except OutboundTimeout as exc:
            return await self._failed(
                execution, tenant_id, "TIMEOUT_UNKNOWN", exc.code, exc.message, 504, review=True
            )
        except OutboundBlocked as exc:
            pre_request = {"OUTBOUND_BLOCKED", "OUTBOUND_DNS_REBIND_DETECTED"}
            state = "DENIED" if exc.code in pre_request else "FAILED"
            return await self._failed(
                execution, tenant_id, state, exc.code, exc.message, 403
            )
        latency_ms = int((time.perf_counter() - started) * 1000)

        if credential_id is not None:
            async with tenant_context(self._pool, tenant_id) as conn:
                await CredentialsRepository(conn).touch_last_used(credential_id)

        if response.status_code >= 400:
            return await self._failed(
                execution,
                tenant_id,
                "FAILED",
                "SYS_DEPENDENCY_UNAVAILABLE",
                f"upstream returned {response.status_code}",
                502,
            )

        try:
            parsed = json.loads(response.body.decode("utf-8")) if response.body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return await self._failed(
                execution,
                tenant_id,
                "FAILED",
                "SYS_DEPENDENCY_UNAVAILABLE",
                "tool response is not valid JSON",
                502,
            )

        errors = validate_instance(version.response_schema, parsed)
        if errors:
            return await self._failed(
                execution,
                tenant_id,
                "FAILED",
                "SYS_DEPENDENCY_UNAVAILABLE",
                "tool response does not match schema",
                502,
            )

        output = _whitelist(parsed, version.response_fields)
        async with tenant_context(self._pool, tenant_id) as conn:
            final = await ExecutionsRepository(conn).mark_state(
                execution.id,
                "SUCCEEDED",
                output_summary=output,
                latency_ms=latency_ms,
                response_bytes=len(response.body),
                finished=True,
            )
        return ToolCallOutcome(
            success=True,
            execution=final or execution,
            result={"executionId": execution.id, "result": output},
        )

    async def record_review(
        self,
        *,
        tenant_id: str,
        execution_id: str,
        review_status: str,
        note: str | None = None,
    ) -> ExecutionRecord:
        if review_status not in {
            "confirmed_executed",
            "confirmed_not_executed",
            "inconclusive",
        }:
            raise ValueError("invalid review status")
        async with tenant_context(self._pool, tenant_id) as conn:
            repo = ExecutionsRepository(conn)
            execution = await repo.find_by_id(execution_id)
            if execution is None:
                raise ValueError("execution not found")
            if execution.state != "TIMEOUT_UNKNOWN":
                raise ValueError("execution is not awaiting review")
            updated = await repo.set_review(execution.id, review_status, note)
        assert updated is not None
        return updated

    # --- 结果写入 --------------------------------------------------------------
    async def _denied(
        self,
        context: ValidationContext,
        result: ChainResult,
        key: str,
        agent_run_id: str | None,
        conversation_id: str | None,
        trace_id: str | None,
        is_test: bool,
    ) -> ToolCallOutcome:
        failure = result.failure
        assert failure is not None
        if failure.code == "CONFIRMATION_REQUIRED":
            return await self._await_confirmation(
                context,
                key,
                agent_run_id,
                conversation_id,
                trace_id,
                is_test,
            )
        if context.version is None:
            await self._audit_deny(context.tenant_id, failure, None)
            return ToolCallOutcome(
                success=False,
                execution=None,
                result=None,
                error_code=failure.code,
                message=failure.code,
                status=failure.status,
            )
        async with tenant_context(self._pool, context.tenant_id) as conn:
            repo = ExecutionsRepository(conn)
            record = await repo.insert_requested(
                tenant_id=context.tenant_id,
                workspace_id=context.workspace_id,
                agent_run_id=agent_run_id,
                conversation_id=conversation_id,
                tool_version_id=context.version.id,
                idempotency_key=key,
                input_summary=_summary(context.params, ""),
                trace_id=trace_id,
                is_test=is_test,
            )
            if record is None:
                current = await repo.find_by_key(context.version.id, key)
                if current is not None and current.state not in {"REQUESTED", "VALIDATING"}:
                    return _replay(current)
                return ToolCallOutcome(
                    success=False,
                    execution=current,
                    result=None,
                    error_code="IDEMPOTENCY_CONFLICT",
                    message="execution with this key is in progress",
                    status=409,
                )
            record = await repo.mark_state(
                record.id,
                "DENIED",
                step=failure.step,
                deny_code=failure.code,
                finished=True,
            )
        await self._audit_deny(context.tenant_id, failure, context.version.id)
        assert record is not None
        return ToolCallOutcome(
            success=False,
            execution=record,
            result=None,
            error_code=failure.code,
            message=failure.details or failure.code,
            status=failure.status,
        )

    async def _await_confirmation(
        self,
        context: ValidationContext,
        key: str,
        agent_run_id: str | None,
        conversation_id: str | None,
        trace_id: str | None,
        is_test: bool,
    ) -> ToolCallOutcome:
        version = context.version
        if version is None:
            raise RuntimeError("confirmation requires a tool version")
        encrypted = self._encrypt_params(context.params, key)
        async with tenant_context(self._pool, context.tenant_id) as conn:
            repo = ExecutionsRepository(conn)
            record = await repo.insert_requested(
                tenant_id=context.tenant_id,
                workspace_id=context.workspace_id,
                agent_run_id=agent_run_id,
                conversation_id=conversation_id,
                tool_version_id=version.id,
                idempotency_key=key,
                input_summary=_summary(context.params, ""),
                trace_id=trace_id,
                is_test=is_test,
                params_ciphertext=encrypted,
            )
            if record is None:
                record = await repo.find_by_key(version.id, key)
                if record is None:
                    raise RuntimeError("confirmation execution could not be recorded")
                if record.state != "NEEDS_CONFIRMATION":
                    return _replay(record)
            else:
                record = await repo.mark_state(
                    record.id,
                    "NEEDS_CONFIRMATION",
                    step=7,
                    deny_code="CONFIRMATION_REQUIRED",
                )
            assert record is not None
            approval = await ApprovalsRepository(conn).create_pending(
                execution_id=record.id,
                tenant_id=context.tenant_id,
                workspace_id=context.workspace_id,
                risk_level=version.risk_level,
                requested_by=None,
                timeout_minutes=self._settings.approval_timeout_minutes,
            )
        await self._audit.record(
            actor_type="system",
            actor_id=None,
            action="tool.execute.confirm",
            resource_type="tool_execution",
            decision="allow",
            tenant_id=context.tenant_id,
            details={
                "executionId": record.id,
                "approvalId": approval.id,
                "riskLevel": version.risk_level,
            },
        )
        return ToolCallOutcome(
            success=False,
            execution=record,
            result={"executionId": record.id, "approvalId": approval.id},
            error_code="CONFIRMATION_REQUIRED",
            message="tool execution requires approval",
            status=409,
        )

    async def resume(
        self, *, tenant_id: str, execution_id: str
    ) -> ToolCallOutcome:
        async with tenant_context(self._pool, tenant_id) as conn:
            executions = ExecutionsRepository(conn)
            execution = await executions.find_by_id(execution_id)
            if execution is None:
                raise RuntimeError("execution not found")
            if execution.state != "NEEDS_CONFIRMATION":
                raise RuntimeError("execution is not awaiting confirmation")
            approval = await ApprovalsRepository(conn).find_by_execution(execution.id)
            if (
                approval is None
                or approval.state != "approved"
                or approval.expires_at <= _now()
            ):
                raise RuntimeError("approval is not valid")
            version = await ToolVersionsRepository(conn).find_by_id(
                execution.tool_version_id
            )
            tool = (
                None
                if version is None
                else await ToolsRepository(conn).find_by_id(version.tool_id)
            )
            binding = await _binding_for(conn, "", execution.tool_version_id, True)
        params = self._decrypt_params(execution, tenant_id)
        context = ValidationContext(
            tenant_id=tenant_id,
            workspace_id=execution.workspace_id,
            agent_version_id="",
            autonomy="A1",
            tool=tool,
            version=version,
            binding=binding,
            params=params,
            conversation_id=execution.conversation_id,
            existing=execution,
            approved=True,
        )
        result = await evaluate(context, identity=self._identity, outbound=self._outbound)
        if result.failure is not None:
            failure = result.failure
            async with tenant_context(self._pool, tenant_id) as conn:
                final = await ExecutionsRepository(conn).mark_state(
                    execution.id,
                    "DENIED",
                    step=failure.step,
                    deny_code=failure.code,
                    finished=True,
                )
            await self._audit_deny(tenant_id, failure, version.id if version else None)
            return ToolCallOutcome(
                success=False,
                execution=final or execution,
                result=None,
                error_code=failure.code,
                message=failure.details or failure.code,
                status=failure.status,
            )
        assert version is not None and tool is not None
        return await self._send(
            execution,
            context,
            result,
            tool,
            version,
            tenant_id,
            execution.workspace_id,
            execution.agent_run_id,
        )

    async def _audit_deny(
        self, tenant_id: str, failure: Any, tool_version_id: str | None
    ) -> None:
        await self._audit.record(
            actor_type="system",
            actor_id=None,
            action="tool.execute",
            resource_type="tool",
            decision="deny",
            tenant_id=tenant_id,
            details={
                "step": failure.step,
                "code": failure.code,
                "toolVersionId": tool_version_id,
            },
        )

    async def _mocked(
        self,
        execution: ExecutionRecord,
        version: ToolVersionRecord,
        params: dict[str, Any],
    ) -> ToolCallOutcome:
        plan = {
            "kind": "plan",
            "method": version.method,
            "toolVersionId": version.id,
            "params": _redact(params),
            "reason": "A0_WRITE",
        }
        async with tenant_context(self._pool, execution.tenant_id) as conn:
            final = await ExecutionsRepository(conn).mark_state(
                execution.id, "MOCKED", output_summary=plan, finished=True
            )
        return ToolCallOutcome(
            success=True,
            execution=final or execution,
            result={"executionId": execution.id, "result": plan},
        )

    async def _failed(
        self,
        execution: ExecutionRecord,
        tenant_id: str,
        state: str,
        code: str,
        message: str,
        status: int,
        *,
        review: bool = False,
    ) -> ToolCallOutcome:
        async with tenant_context(self._pool, tenant_id) as conn:
            repo = ExecutionsRepository(conn)
            final = await repo.mark_state(
                execution.id, state, deny_code=code, finished=True
            )
            if review and final is not None:
                final = await repo.set_review(final.id, "pending", message)
        await self._audit.record(
            actor_type="system",
            actor_id=None,
            action="tool.execute",
            resource_type="tool",
            decision="deny",
            tenant_id=tenant_id,
            details={"state": state, "code": code, "executionId": execution.id},
        )
        return ToolCallOutcome(
            success=False,
            execution=final or execution,
            result=None,
            error_code=code,
            message=message,
            status=status,
        )

    def _encrypt_params(self, params: dict[str, Any], ref: str) -> bytes | None:
        store = self._secret_store_value()
        if store is None:
            return None
        return store.encrypt(
            scope="tool_params",
            ref_key=ref,
            plaintext=json.dumps(params, ensure_ascii=False, sort_keys=True),
        )

    def _decrypt_params(self, execution: ExecutionRecord, tenant_id: str) -> dict[str, Any]:
        ciphertext = execution.params_ciphertext
        if ciphertext is None:
            return {}
        store = self._secret_store_value()
        if store is None:
            return {}
        plaintext = store.decrypt(
            scope="tool_params",
            ref_key=execution.idempotency_key,
            ciphertext=ciphertext,
        )
        data = json.loads(plaintext)
        return data if isinstance(data, dict) else {}

    def _secret_store_value(self) -> SecretStore | None:
        if self._secret_store is not None:
            return self._secret_store
        try:
            self._secret_store = SecretStore.from_config(
                self._settings.secret_encryption_key
            )
        except SecretStoreError as exc:
            raise RuntimeError("SECRET_ENCRYPTION_KEY is invalid") from exc
        return self._secret_store

    async def _decrypt(self, credential_id: str, tenant_id: str) -> str | None:
        store = self._secret_store
        if store is None:
            try:
                store = SecretStore.from_config(self._settings.secret_encryption_key)
            except SecretStoreError as exc:
                raise RuntimeError("SECRET_ENCRYPTION_KEY is invalid") from exc
            self._secret_store = store
        if store is None:
            return None
        async with tenant_context(self._pool, tenant_id) as conn:
            ciphertext = await CredentialsRepository(conn).find_ciphertext(credential_id)
        if ciphertext is None:
            return None
        return store.decrypt(
            scope="tool_credential", ref_key=credential_id, ciphertext=ciphertext
        )


async def _binding_for(
    conn: Any,
    agent_version_id: str,
    tool_version_id: str,
    is_test: bool,
) -> BindingRecord | None:
    if is_test:
        return BindingRecord(
            agent_version_id="",
            tool_version_id=tool_version_id,
            tenant_id="",
            workspace_id="",
            risk_level="",
        )
    return await BindingsRepository(conn).find(agent_version_id, tool_version_id)


def _replay(execution: ExecutionRecord) -> ToolCallOutcome:
    if execution.state == "TIMEOUT_UNKNOWN":
        return ToolCallOutcome(
            success=False,
            execution=execution,
            result={"executionId": execution.id, "result": execution.output_summary},
            error_code="TOOL_TIMEOUT_UNKNOWN",
            message=f"result unknown; review={execution.review_status}",
            status=504,
            review_status=execution.review_status,
        )
    success = execution.state in {"SUCCEEDED", "MOCKED"}
    return ToolCallOutcome(
        success=success,
        execution=execution,
        result={"executionId": execution.id, "result": execution.output_summary},
        error_code=None if success else execution.deny_code,
        status=200 if success else 409,
        review_status=execution.review_status,
    )


def _summary(params: dict[str, Any], business_action_ref: str) -> dict[str, Any]:
    return {"businessActionRef": business_action_ref, "params": _redact(params)}


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: ("***" if SENSITIVE_KEY.search(str(key)) else _redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _whitelist(parsed: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(parsed, dict):
        raise ValueError("tool response must be a JSON object")
    return {field: parsed[field] for field in fields if field in parsed}


def _now() -> Any:
    from datetime import UTC, datetime

    return datetime.now(UTC)


def _host_of(url: str) -> str:

    return (urlsplit(url).hostname or "").lower()
