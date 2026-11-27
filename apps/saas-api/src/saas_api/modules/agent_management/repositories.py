from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ...database.repository import Repository


@dataclass(frozen=True)
class AgentRecord:
    id: str
    tenant_id: str
    workspace_id: str
    name: str
    status: str
    draft_snapshot: dict[str, Any]
    active_version_id: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "workspaceId": self.workspace_id,
            "name": self.name,
            "status": self.status,
            "draftSnapshot": self.draft_snapshot,
            "activeVersionId": self.active_version_id,
        }


@dataclass(frozen=True)
class AgentVersionRecord:
    id: str
    agent_id: str
    version_no: int
    snapshot: dict[str, Any]
    checksum: str
    created_by: str | None
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "agentId": self.agent_id,
            "versionNo": self.version_no,
            "snapshot": self.snapshot,
            "checksum": self.checksum,
            "createdBy": self.created_by,
            "createdAt": self.created_at.isoformat(),
        }


class AgentsRepository(Repository):
    async def create(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        name: str,
        draft_snapshot: dict[str, Any],
    ) -> AgentRecord:
        agent_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO agent.agents (id, tenant_id, workspace_id, name, draft_snapshot)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, tenant_id, workspace_id, name, status,
                          draft_snapshot, active_version_id
                """,
                [agent_id, tenant_id, workspace_id, name, Jsonb(draft_snapshot)],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("agent insert returned no row")
        return _agent(row)

    async def find_by_id(self, agent_id: str) -> AgentRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, name, status,
                       draft_snapshot, active_version_id
                  FROM agent.agents WHERE id = %s
                """,
                [agent_id],
            )
            row = await cur.fetchone()
        return None if row is None else _agent(row)

    async def lock(self, agent_id: str) -> AgentRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, name, status,
                       draft_snapshot, active_version_id
                  FROM agent.agents WHERE id = %s FOR UPDATE
                """,
                [agent_id],
            )
            row = await cur.fetchone()
        return None if row is None else _agent(row)

    async def find_by_name(self, workspace_id: str, name: str) -> AgentRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, name, status,
                       draft_snapshot, active_version_id
                  FROM agent.agents WHERE workspace_id = %s AND name = %s
                """,
                [workspace_id, name],
            )
            row = await cur.fetchone()
        return None if row is None else _agent(row)

    async def list_for_workspace(self, workspace_id: str) -> list[AgentRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, name, status,
                       draft_snapshot, active_version_id
                  FROM agent.agents
                 WHERE workspace_id = %s
                 ORDER BY name
                """,
                [workspace_id],
            )
            rows = await cur.fetchall()
        return [_agent(row) for row in rows]

    async def update_draft(
        self, agent_id: str, draft_snapshot: dict[str, Any]
    ) -> AgentRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                UPDATE agent.agents
                   SET draft_snapshot = %s, updated_at = now()
                 WHERE id = %s
                RETURNING id, tenant_id, workspace_id, name, status,
                          draft_snapshot, active_version_id
                """,
                [Jsonb(draft_snapshot), agent_id],
            )
            row = await cur.fetchone()
        return None if row is None else _agent(row)

    async def set_status(self, agent_id: str, status: str) -> None:
        await self.conn.execute(
            "UPDATE agent.agents SET status = %s, updated_at = now() WHERE id = %s",
            [status, agent_id],
        )

    async def set_active_version(self, agent_id: str, version_id: str) -> None:
        await self.conn.execute(
            """
            UPDATE agent.agents
               SET active_version_id = %s, updated_at = now()
             WHERE id = %s
            """,
            [version_id, agent_id],
        )


class AgentVersionsRepository(Repository):
    async def max_version_no(self, agent_id: str) -> int:
        async with self.conn.cursor() as cur:
            await cur.execute(
                "SELECT COALESCE(max(version_no), 0) FROM agent.agent_versions WHERE agent_id = %s",
                [agent_id],
            )
            row = await cur.fetchone()
        return 0 if row is None else int(row[0])

    async def create(
        self,
        *,
        agent_id: str,
        tenant_id: str,
        workspace_id: str,
        version_no: int,
        snapshot: dict[str, Any],
        checksum: str,
        created_by: str | None,
    ) -> AgentVersionRecord:
        version_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO agent.agent_versions
                  (id, agent_id, tenant_id, workspace_id, version_no,
                   snapshot_json, checksum, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, agent_id, version_no, snapshot_json, checksum,
                          created_by, created_at
                """,
                [
                    version_id,
                    agent_id,
                    tenant_id,
                    workspace_id,
                    version_no,
                    Jsonb(snapshot),
                    checksum,
                    created_by,
                ],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("agent version insert returned no row")
        return _version(row)

    async def find_by_id(self, version_id: str) -> AgentVersionRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, agent_id, version_no, snapshot_json, checksum,
                       created_by, created_at
                  FROM agent.agent_versions WHERE id = %s
                """,
                [version_id],
            )
            row = await cur.fetchone()
        return None if row is None else _version(row)

    async def list_for_agent(self, agent_id: str) -> list[AgentVersionRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, agent_id, version_no, snapshot_json, checksum,
                       created_by, created_at
                  FROM agent.agent_versions
                 WHERE agent_id = %s
                 ORDER BY version_no
                """,
                [agent_id],
            )
            rows = await cur.fetchall()
        return [_version(row) for row in rows]


def _agent(row: dict[str, Any]) -> AgentRecord:
    return AgentRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        name=str(row["name"]),
        status=str(row["status"]),
        draft_snapshot=dict(row["draft_snapshot"] or {}),
        active_version_id=(
            None if row["active_version_id"] is None else str(row["active_version_id"])
        ),
    )


def _version(row: dict[str, Any]) -> AgentVersionRecord:
    return AgentVersionRecord(
        id=str(row["id"]),
        agent_id=str(row["agent_id"]),
        version_no=int(row["version_no"]),
        snapshot=dict(row["snapshot_json"] or {}),
        checksum=str(row["checksum"]),
        created_by=None if row["created_by"] is None else str(row["created_by"]),
        created_at=row["created_at"],
    )
