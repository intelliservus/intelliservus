from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from psycopg.rows import dict_row

from ...database.repository import Repository


@dataclass(frozen=True)
class AuditLogRecord:
    id: int
    actor_type: str
    actor_id: str | None
    action: str
    resource_type: str
    resource_id: str | None
    tenant_id: str | None
    workspace_id: str | None
    decision: str
    details: dict[str, Any]
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "actorType": self.actor_type,
            "actorId": self.actor_id,
            "action": self.action,
            "resourceType": self.resource_type,
            "resourceId": self.resource_id,
            "tenantId": self.tenant_id,
            "workspaceId": self.workspace_id,
            "decision": self.decision,
            "details": self.details,
            "createdAt": self.created_at.isoformat(),
        }


class AuditLogsRepository(Repository):
    async def list_page(
        self,
        *,
        limit: int,
        cursor: tuple[datetime, int] | None,
        action: str | None,
        decision: str | None,
        resource_type: str | None,
        actor_id: str | None,
        start: datetime | None,
        end: datetime | None,
    ) -> list[AuditLogRecord]:
        clauses: list[str] = []
        params: list[Any] = []
        if action is not None:
            clauses.append("action = %s")
            params.append(action)
        if decision is not None:
            clauses.append("decision = %s")
            params.append(decision)
        if resource_type is not None:
            clauses.append("resource_type = %s")
            params.append(resource_type)
        if actor_id is not None:
            clauses.append("actor_id = %s")
            params.append(actor_id)
        if start is not None:
            clauses.append("created_at >= %s")
            params.append(start)
        if end is not None:
            clauses.append("created_at <= %s")
            params.append(end)
        if cursor is not None:
            clauses.append("(created_at, id) < (%s, %s)")
            params.extend(cursor)

        sql = (
            "SELECT id, actor_type, actor_id, action, resource_type, resource_id, "
            "tenant_id, workspace_id, decision, details, created_at "
            "FROM audit.audit_logs"
        )
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY created_at DESC, id DESC LIMIT %s"
        params.append(limit + 1)

        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(sql, params)
            rows = await cur.fetchall()
        return [_record(row) for row in rows]


def _record(row: dict[str, Any]) -> AuditLogRecord:
    return AuditLogRecord(
        id=int(row["id"]),
        actor_type=str(row["actor_type"]),
        actor_id=None if row["actor_id"] is None else str(row["actor_id"]),
        action=str(row["action"]),
        resource_type=str(row["resource_type"]),
        resource_id=None if row["resource_id"] is None else str(row["resource_id"]),
        tenant_id=None if row["tenant_id"] is None else str(row["tenant_id"]),
        workspace_id=None if row["workspace_id"] is None else str(row["workspace_id"]),
        decision=str(row["decision"]),
        details=dict(row["details"]),
        created_at=row["created_at"],
    )
