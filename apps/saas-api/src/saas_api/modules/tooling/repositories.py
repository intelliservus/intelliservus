from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ...database.repository import Repository


@dataclass(frozen=True)
class ToolRecord:
    id: str
    tenant_id: str
    workspace_id: str
    name: str
    description: str | None
    status: str
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "workspaceId": self.workspace_id,
            "name": self.name,
            "description": self.description,
            "status": self.status,
            "createdAt": self.created_at.isoformat(),
        }


@dataclass(frozen=True)
class ToolVersionRecord:
    id: str
    tool_id: str
    tenant_id: str
    workspace_id: str
    version_no: int
    method: str
    url_template: str
    request_schema: dict[str, Any]
    response_schema: dict[str, Any]
    response_fields: tuple[str, ...]
    risk_level: str
    identity_level: str | None
    ownership_required: bool
    resource_param: str | None
    timeout_ms: int
    retry_policy: dict[str, Any]
    checksum: str
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "toolId": self.tool_id,
            "versionNo": self.version_no,
            "method": self.method,
            "urlTemplate": self.url_template,
            "requestSchema": self.request_schema,
            "responseSchema": self.response_schema,
            "responseFields": list(self.response_fields),
            "riskLevel": self.risk_level,
            "identityLevel": self.identity_level,
            "ownershipRequired": self.ownership_required,
            "resourceParam": self.resource_param,
            "timeoutMs": self.timeout_ms,
            "retryPolicy": self.retry_policy,
            "checksum": self.checksum,
            "createdAt": self.created_at.isoformat(),
        }


@dataclass(frozen=True)
class CredentialRecord:
    id: str
    tool_id: str
    tenant_id: str
    workspace_id: str
    mask: str
    header_name: str
    header_prefix: str
    allowed_host: str
    status: str
    rotated_from: str | None
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "toolId": self.tool_id,
            "mask": self.mask,
            "headerName": self.header_name,
            "headerPrefix": self.header_prefix,
            "allowedHost": self.allowed_host,
            "status": self.status,
            "rotatedFrom": self.rotated_from,
            "lastUsedAt": None if self.last_used_at is None else self.last_used_at.isoformat(),
            "revokedAt": None if self.revoked_at is None else self.revoked_at.isoformat(),
            "createdAt": self.created_at.isoformat(),
        }


@dataclass(frozen=True)
class BindingRecord:
    agent_version_id: str
    tool_version_id: str
    tenant_id: str
    workspace_id: str
    risk_level: str


@dataclass(frozen=True)
class ExecutionRecord:
    id: str
    tenant_id: str
    workspace_id: str
    agent_run_id: str | None
    conversation_id: str | None
    tool_version_id: str
    idempotency_key: str
    state: str
    step: int | None
    deny_code: str | None
    input_summary: dict[str, Any]
    output_summary: dict[str, Any]
    latency_ms: int | None
    response_bytes: int | None
    trace_id: str | None
    is_test: bool
    review_status: str
    review_note: str | None
    created_at: datetime
    finished_at: datetime | None
    params_ciphertext: bytes | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "toolVersionId": self.tool_version_id,
            "agentRunId": self.agent_run_id,
            "state": self.state,
            "step": self.step,
            "denyCode": self.deny_code,
            "inputSummary": self.input_summary,
            "outputSummary": self.output_summary,
            "latencyMs": self.latency_ms,
            "responseBytes": self.response_bytes,
            "isTest": self.is_test,
            "reviewStatus": self.review_status,
            "createdAt": self.created_at.isoformat(),
            "finishedAt": None if self.finished_at is None else self.finished_at.isoformat(),
        }

    def summary(self) -> dict[str, Any]:
        """注入 Run 的轻量摘要，不含输入输出全文。"""
        return {
            "executionId": self.id,
            "toolVersionId": self.tool_version_id,
            "state": self.state,
            "denyCode": self.deny_code,
            "latencyMs": self.latency_ms,
            "reviewStatus": self.review_status,
        }


def _tool(row: dict[str, Any]) -> ToolRecord:
    return ToolRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        name=str(row["name"]),
        description=row["description"],
        status=str(row["status"]),
        created_at=row["created_at"],
    )


def _version(row: dict[str, Any]) -> ToolVersionRecord:
    return ToolVersionRecord(
        id=str(row["id"]),
        tool_id=str(row["tool_id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        version_no=int(row["version_no"]),
        method=str(row["method"]),
        url_template=str(row["url_template"]),
        request_schema=dict(row["request_schema"]),
        response_schema=dict(row["response_schema"]),
        response_fields=tuple(row["response_fields"] or ()),
        risk_level=str(row["risk_level"]),
        identity_level=row["identity_level"],
        ownership_required=bool(row["ownership_required"]),
        resource_param=row["resource_param"],
        timeout_ms=int(row["timeout_ms"]),
        retry_policy=dict(row["retry_policy"]),
        checksum=str(row["checksum"]),
        created_at=row["created_at"],
    )


def _credential(row: dict[str, Any]) -> CredentialRecord:
    return CredentialRecord(
        id=str(row["id"]),
        tool_id=str(row["tool_id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        mask=str(row["mask"]),
        header_name=str(row["header_name"]),
        header_prefix=str(row["header_prefix"]),
        allowed_host=str(row["allowed_host"]),
        status=str(row["status"]),
        rotated_from=None if row["rotated_from"] is None else str(row["rotated_from"]),
        last_used_at=row["last_used_at"],
        revoked_at=row["revoked_at"],
        created_at=row["created_at"],
    )


def _execution(row: dict[str, Any]) -> ExecutionRecord:
    return ExecutionRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        agent_run_id=None if row["agent_run_id"] is None else str(row["agent_run_id"]),
        conversation_id=(
            None if row["conversation_id"] is None else str(row["conversation_id"])
        ),
        tool_version_id=str(row["tool_version_id"]),
        idempotency_key=str(row["idempotency_key"]),
        state=str(row["state"]),
        step=None if row["step"] is None else int(row["step"]),
        deny_code=row["deny_code"],
        input_summary=dict(row["input_summary"] or {}),
        output_summary=dict(row["output_summary"] or {}),
        latency_ms=row["latency_ms"],
        response_bytes=row["response_bytes"],
        trace_id=row["trace_id"],
        is_test=bool(row["is_test"]),
        review_status=str(row["review_status"]),
        review_note=row["review_note"],
        created_at=row["created_at"],
        finished_at=row["finished_at"],
        params_ciphertext=(
            None if row.get("params_ciphertext") is None else bytes(row["params_ciphertext"])
        ),
    )


_TOOL_COLUMNS = "id, tenant_id, workspace_id, name, description, status, created_at"
_VERSION_COLUMNS = (
    "id, tool_id, tenant_id, workspace_id, version_no, method, url_template, "
    "request_schema, response_schema, response_fields, risk_level, identity_level, "
    "ownership_required, resource_param, timeout_ms, retry_policy, checksum, created_at"
)
_CREDENTIAL_COLUMNS = (
    "id, tool_id, tenant_id, workspace_id, mask, header_name, header_prefix, "
    "allowed_host, status, rotated_from, last_used_at, revoked_at, created_at"
)
_EXECUTION_COLUMNS = (
    "id, tenant_id, workspace_id, agent_run_id, conversation_id, tool_version_id, "
    "idempotency_key, state, step, deny_code, input_summary, output_summary, "
    "latency_ms, response_bytes, trace_id, is_test, review_status, review_note, "
    "created_at, finished_at, params_ciphertext"
)


class ToolsRepository(Repository):
    async def create(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        name: str,
        description: str | None,
        created_by: str | None,
    ) -> ToolRecord:
        tool_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"""
                INSERT INTO tooling.tools
                  (id, tenant_id, workspace_id, name, description, created_by)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING {_TOOL_COLUMNS}
                """,
                [tool_id, tenant_id, workspace_id, name, description, created_by],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("tool insert returned no row")
        return _tool(row)

    async def find_by_id(self, tool_id: str) -> ToolRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_TOOL_COLUMNS} FROM tooling.tools WHERE id = %s", [tool_id]
            )
            row = await cur.fetchone()
        return None if row is None else _tool(row)

    async def find_by_name(self, workspace_id: str, name: str) -> ToolRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_TOOL_COLUMNS} FROM tooling.tools "
                "WHERE workspace_id = %s AND name = %s",
                [workspace_id, name],
            )
            row = await cur.fetchone()
        return None if row is None else _tool(row)

    async def list_for_workspace(self, workspace_id: str) -> list[ToolRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_TOOL_COLUMNS} FROM tooling.tools "
                "WHERE workspace_id = %s ORDER BY name",
                [workspace_id],
            )
            rows = await cur.fetchall()
        return [_tool(row) for row in rows]

    async def list_versions(self, tool_id: str) -> list[ToolVersionRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_VERSION_COLUMNS} FROM tooling.tool_versions "
                "WHERE tool_id = %s ORDER BY version_no",
                [tool_id],
            )
            rows = await cur.fetchall()
        return [_version(row) for row in rows]


class ToolVersionsRepository(Repository):
    async def create(
        self,
        *,
        tool_id: str,
        tenant_id: str,
        workspace_id: str,
        method: str,
        url_template: str,
        request_schema: dict[str, Any],
        response_schema: dict[str, Any],
        response_fields: list[str],
        risk_level: str,
        identity_level: str | None,
        ownership_required: bool,
        resource_param: str | None,
        timeout_ms: int,
        retry_policy: dict[str, Any],
        checksum: str,
        created_by: str | None,
    ) -> ToolVersionRecord:
        version_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"""
                INSERT INTO tooling.tool_versions
                  (id, tool_id, tenant_id, workspace_id, version_no, method,
                   url_template, request_schema, response_schema, response_fields,
                   risk_level, identity_level, ownership_required, resource_param,
                   timeout_ms, retry_policy, checksum, created_by)
                SELECT %s, %s, %s, %s, COALESCE(MAX(version_no), 0) + 1, %s, %s,
                       %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                  FROM tooling.tool_versions WHERE tool_id = %s
                RETURNING {_VERSION_COLUMNS}
                """,
                [
                    version_id,
                    tool_id,
                    tenant_id,
                    workspace_id,
                    method,
                    url_template,
                    Jsonb(request_schema),
                    Jsonb(response_schema),
                    list(response_fields),
                    risk_level,
                    identity_level,
                    ownership_required,
                    resource_param,
                    timeout_ms,
                    Jsonb(retry_policy),
                    checksum,
                    created_by,
                    tool_id,
                ],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("tool version insert returned no row")
        return _version(row)

    async def find_by_id(self, version_id: str) -> ToolVersionRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_VERSION_COLUMNS} FROM tooling.tool_versions WHERE id = %s",
                [version_id],
            )
            row = await cur.fetchone()
        return None if row is None else _version(row)

    async def latest(self, tool_id: str) -> ToolVersionRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_VERSION_COLUMNS} FROM tooling.tool_versions "
                "WHERE tool_id = %s ORDER BY version_no DESC LIMIT 1",
                [tool_id],
            )
            row = await cur.fetchone()
        return None if row is None else _version(row)


class CredentialsRepository(Repository):
    async def create(
        self,
        *,
        tool_id: str,
        tenant_id: str,
        workspace_id: str,
        ciphertext: bytes,
        mask: str,
        header_name: str,
        header_prefix: str,
        allowed_host: str,
        rotated_from: str | None,
        created_by: str | None,
        credential_id: str | None = None,
    ) -> CredentialRecord:
        credential_id = credential_id or str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"""
                INSERT INTO tooling.tool_credentials
                  (id, tool_id, tenant_id, workspace_id, ciphertext, mask,
                   header_name, header_prefix, allowed_host, rotated_from, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING {_CREDENTIAL_COLUMNS}
                """,
                [
                    credential_id,
                    tool_id,
                    tenant_id,
                    workspace_id,
                    ciphertext,
                    mask,
                    header_name,
                    header_prefix,
                    allowed_host,
                    rotated_from,
                    created_by,
                ],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("credential insert returned no row")
        return _credential(row)

    async def find_by_id(self, credential_id: str) -> CredentialRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_CREDENTIAL_COLUMNS} FROM tooling.tool_credentials WHERE id = %s",
                [credential_id],
            )
            row = await cur.fetchone()
        return None if row is None else _credential(row)

    async def find_active(self, tool_id: str) -> CredentialRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_CREDENTIAL_COLUMNS} FROM tooling.tool_credentials "
                "WHERE tool_id = %s AND status = 'active'",
                [tool_id],
            )
            row = await cur.fetchone()
        return None if row is None else _credential(row)

    async def find_for_execution(self, tool_id: str) -> CredentialRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_CREDENTIAL_COLUMNS} FROM tooling.tool_credentials "
                "WHERE tool_id = %s AND status IN ('active', 'rotating') "
                "ORDER BY (status = 'active') DESC, created_at DESC LIMIT 1",
                [tool_id],
            )
            row = await cur.fetchone()
        return None if row is None else _credential(row)

    async def list_for_tool(self, tool_id: str) -> list[CredentialRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_CREDENTIAL_COLUMNS} FROM tooling.tool_credentials "
                "WHERE tool_id = %s ORDER BY created_at DESC",
                [tool_id],
            )
            rows = await cur.fetchall()
        return [_credential(row) for row in rows]

    async def find_ciphertext(self, credential_id: str) -> bytes | None:
        async with self.conn.cursor() as cur:
            await cur.execute(
                "SELECT ciphertext FROM tooling.tool_credentials WHERE id = %s",
                [credential_id],
            )
            row = await cur.fetchone()
        return None if row is None else bytes(row[0])

    async def mark_rotating(self, credential_id: str) -> None:
        async with self.conn.cursor() as cur:
            await cur.execute(
                "UPDATE tooling.tool_credentials SET status = 'rotating' "
                "WHERE id = %s AND status = 'active'",
                [credential_id],
            )

    async def revoke(self, credential_id: str) -> None:
        async with self.conn.cursor() as cur:
            await cur.execute(
                "UPDATE tooling.tool_credentials "
                "SET status = 'revoked', revoked_at = now() WHERE id = %s",
                [credential_id],
            )

    async def touch_last_used(self, credential_id: str) -> None:
        async with self.conn.cursor() as cur:
            await cur.execute(
                "UPDATE tooling.tool_credentials SET last_used_at = now() WHERE id = %s",
                [credential_id],
            )


class BindingsRepository(Repository):
    async def add(
        self,
        *,
        agent_version_id: str,
        tool_version_id: str,
        tenant_id: str,
        workspace_id: str,
        risk_level: str,
    ) -> None:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO tooling.agent_tool_bindings
                  (agent_version_id, tool_version_id, tenant_id, workspace_id, risk_level)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                [agent_version_id, tool_version_id, tenant_id, workspace_id, risk_level],
            )

    async def list_for_version(self, agent_version_id: str) -> list[BindingRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT agent_version_id, tool_version_id, tenant_id, workspace_id, risk_level
                  FROM tooling.agent_tool_bindings
                 WHERE agent_version_id = %s
                 ORDER BY tool_version_id
                """,
                [agent_version_id],
            )
            rows = await cur.fetchall()
        return [
            BindingRecord(
                agent_version_id=str(row["agent_version_id"]),
                tool_version_id=str(row["tool_version_id"]),
                tenant_id=str(row["tenant_id"]),
                workspace_id=str(row["workspace_id"]),
                risk_level=str(row["risk_level"]),
            )
            for row in rows
        ]

    async def find(
        self, agent_version_id: str, tool_version_id: str
    ) -> BindingRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT agent_version_id, tool_version_id, tenant_id, workspace_id, risk_level
                  FROM tooling.agent_tool_bindings
                 WHERE agent_version_id = %s AND tool_version_id = %s
                """,
                [agent_version_id, tool_version_id],
            )
            row = await cur.fetchone()
        if row is None:
            return None
        return BindingRecord(
            agent_version_id=str(row["agent_version_id"]),
            tool_version_id=str(row["tool_version_id"]),
            tenant_id=str(row["tenant_id"]),
            workspace_id=str(row["workspace_id"]),
            risk_level=str(row["risk_level"]),
        )


class ExecutionsRepository(Repository):
    async def insert_requested(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        agent_run_id: str | None,
        conversation_id: str | None,
        tool_version_id: str,
        idempotency_key: str,
        input_summary: dict[str, Any],
        trace_id: str | None,
        is_test: bool,
        params_ciphertext: bytes | None = None,
    ) -> ExecutionRecord | None:
        execution_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"""
                INSERT INTO tooling.tool_executions
                  (id, tenant_id, workspace_id, agent_run_id, conversation_id,
                   tool_version_id, idempotency_key, state, input_summary, trace_id,
                   is_test, params_ciphertext)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'REQUESTED', %s, %s, %s, %s)
                ON CONFLICT (tool_version_id, idempotency_key) DO NOTHING
                RETURNING {_EXECUTION_COLUMNS}
                """,
                [
                    execution_id,
                    tenant_id,
                    workspace_id,
                    agent_run_id,
                    conversation_id,
                    tool_version_id,
                    idempotency_key,
                    Jsonb(input_summary),
                    trace_id,
                    is_test,
                    params_ciphertext,
                ],
            )
            row = await cur.fetchone()
        return None if row is None else _execution(row)

    async def find_by_id(self, execution_id: str) -> ExecutionRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_EXECUTION_COLUMNS} FROM tooling.tool_executions WHERE id = %s",
                [execution_id],
            )
            row = await cur.fetchone()
        return None if row is None else _execution(row)

    async def find_by_key(
        self, tool_version_id: str, idempotency_key: str
    ) -> ExecutionRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_EXECUTION_COLUMNS} FROM tooling.tool_executions "
                "WHERE tool_version_id = %s AND idempotency_key = %s",
                [tool_version_id, idempotency_key],
            )
            row = await cur.fetchone()
        return None if row is None else _execution(row)

    async def list_for_run(self, agent_run_id: str) -> list[ExecutionRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {_EXECUTION_COLUMNS} FROM tooling.tool_executions "
                "WHERE agent_run_id = %s ORDER BY created_at",
                [agent_run_id],
            )
            rows = await cur.fetchall()
        return [_execution(row) for row in rows]

    async def list_for_tool(
        self,
        *,
        tool_id: str,
        limit: int,
        cursor: tuple[datetime, str] | None,
        state: str | None,
    ) -> list[ExecutionRecord]:
        clauses = [
            "tool_version_id IN (SELECT id FROM tooling.tool_versions WHERE tool_id = %s)"
        ]
        params: list[Any] = [tool_id]
        if state is not None:
            clauses.append("state = %s")
            params.append(state)
        if cursor is not None:
            clauses.append("(created_at, id) < (%s, %s)")
            params.extend(cursor)
        params.append(limit + 1)
        sql = (
            f"SELECT {_EXECUTION_COLUMNS} FROM tooling.tool_executions WHERE "
            + " AND ".join(clauses)
            + " ORDER BY created_at DESC, id DESC LIMIT %s"
        )
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(sql, params)
            rows = await cur.fetchall()
        return [_execution(row) for row in rows]

    async def list_trace_for_run(self, agent_run_id: str) -> list[dict[str, Any]]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT e.id, e.tool_version_id, e.idempotency_key, e.state,
                       e.deny_code, e.latency_ms, e.trace_id, e.created_at,
                       e.finished_at, v.risk_level
                  FROM tooling.tool_executions e
                  JOIN tooling.tool_versions v ON v.id = e.tool_version_id
                 WHERE e.agent_run_id = %s
                 ORDER BY e.created_at
                """,
                [agent_run_id],
            )
            rows = await cur.fetchall()
        return [dict(row) for row in rows]

    async def mark_state(
        self,
        execution_id: str,
        state: str,
        *,
        step: int | None = None,
        deny_code: str | None = None,
        output_summary: dict[str, Any] | None = None,
        latency_ms: int | None = None,
        response_bytes: int | None = None,
        finished: bool = False,
    ) -> ExecutionRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"""
                UPDATE tooling.tool_executions
                   SET state = %s,
                       step = COALESCE(%s, step),
                       deny_code = COALESCE(%s, deny_code),
                       output_summary = COALESCE(%s, output_summary),
                       latency_ms = COALESCE(%s, latency_ms),
                       response_bytes = COALESCE(%s, response_bytes),
                       finished_at = CASE WHEN %s THEN now() ELSE finished_at END
                 WHERE id = %s
                RETURNING {_EXECUTION_COLUMNS}
                """,
                [
                    state,
                    step,
                    deny_code,
                    None if output_summary is None else Jsonb(output_summary),
                    latency_ms,
                    response_bytes,
                    finished,
                    execution_id,
                ],
            )
            row = await cur.fetchone()
        return None if row is None else _execution(row)

    async def set_review(
        self, execution_id: str, status: str, note: str | None
    ) -> ExecutionRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"""
                UPDATE tooling.tool_executions
                   SET review_status = %s, review_note = %s
                 WHERE id = %s
                RETURNING {_EXECUTION_COLUMNS}
                """,
                [status, note, execution_id],
            )
            row = await cur.fetchone()
        return None if row is None else _execution(row)


@dataclass(frozen=True)
class ApprovalRecord:
    id: str
    execution_id: str
    tenant_id: str
    workspace_id: str
    risk_level: str
    state: str
    requested_by: str | None
    requested_at: datetime
    expires_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    note: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "executionId": self.execution_id,
            "riskLevel": self.risk_level,
            "state": self.state,
            "requestedAt": self.requested_at.isoformat(),
            "expiresAt": self.expires_at.isoformat(),
            "decidedBy": self.decided_by,
            "decidedAt": None if self.decided_at is None else self.decided_at.isoformat(),
            "note": self.note,
        }


class ApprovalsRepository(Repository):
    async def create_pending(
        self,
        *,
        execution_id: str,
        tenant_id: str,
        workspace_id: str,
        risk_level: str,
        requested_by: str | None,
        timeout_minutes: int,
    ) -> ApprovalRecord:
        approval_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO tooling.tool_approvals
                  (id, execution_id, tenant_id, workspace_id, risk_level,
                   requested_by, expires_at)
                VALUES (%s, %s, %s, %s, %s, %s,
                        now() + (%s || ' minutes')::interval)
                ON CONFLICT (execution_id) DO NOTHING
                RETURNING id, execution_id, tenant_id, workspace_id, risk_level, state,
                          requested_by, requested_at, expires_at, decided_by,
                          decided_at, note
                """,
                [
                    approval_id,
                    execution_id,
                    tenant_id,
                    workspace_id,
                    risk_level,
                    requested_by,
                    str(timeout_minutes),
                ],
            )
            row = await cur.fetchone()
        if row is None:
            existing = await self.find_by_execution(execution_id)
            if existing is None:
                raise RuntimeError("approval insert returned no row")
            return existing
        return _approval(row)

    async def find_by_execution(self, execution_id: str) -> ApprovalRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, execution_id, tenant_id, workspace_id, risk_level, state,
                       requested_by, requested_at, expires_at, decided_by,
                       decided_at, note
                  FROM tooling.tool_approvals WHERE execution_id = %s
                """,
                [execution_id],
            )
            row = await cur.fetchone()
        return None if row is None else _approval(row)

    async def decide(
        self, execution_id: str, *, state: str, decided_by: str | None, note: str | None
    ) -> ApprovalRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                UPDATE tooling.tool_approvals
                   SET state = %s, decided_by = %s, decided_at = now(), note = %s
                 WHERE execution_id = %s AND state = 'pending' AND expires_at > now()
                RETURNING id, execution_id, tenant_id, workspace_id, risk_level, state,
                          requested_by, requested_at, expires_at, decided_by,
                          decided_at, note
                """,
                [state, decided_by, note, execution_id],
            )
            row = await cur.fetchone()
        return None if row is None else _approval(row)

    async def list_pending(self, workspace_id: str) -> list[ApprovalRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, execution_id, tenant_id, workspace_id, risk_level, state,
                       requested_by, requested_at, expires_at, decided_by,
                       decided_at, note
                  FROM tooling.tool_approvals
                 WHERE workspace_id = %s AND state = 'pending' AND expires_at > now()
                 ORDER BY requested_at
                """,
                [workspace_id],
            )
            rows = await cur.fetchall()
        return [_approval(row) for row in rows]


def _approval(row: dict[str, Any]) -> ApprovalRecord:
    return ApprovalRecord(
        id=str(row["id"]),
        execution_id=str(row["execution_id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        risk_level=str(row["risk_level"]),
        state=str(row["state"]),
        requested_by=row["requested_by"],
        requested_at=row["requested_at"],
        expires_at=row["expires_at"],
        decided_by=None if row["decided_by"] is None else str(row["decided_by"]),
        decided_at=row["decided_at"],
        note=row["note"],
    )
