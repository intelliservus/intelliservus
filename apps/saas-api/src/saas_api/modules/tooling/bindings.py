from __future__ import annotations

from typing import Any

from psycopg import AsyncConnection

from .repositories import (
    BindingsRepository,
    ToolsRepository,
    ToolVersionsRepository,
)


async def resolve_bindings(
    conn: AsyncConnection[Any],
    *,
    workspace_id: str,
    tool_version_ids: list[str],
) -> list[tuple[str, str]]:
    """校验快照引用的工具版本，返回 (tool_version_id, risk_level)。"""
    versions_repo = ToolVersionsRepository(conn)
    tools_repo = ToolsRepository(conn)
    resolved: list[tuple[str, str]] = []
    seen: set[str] = set()
    for version_id in tool_version_ids:
        if version_id in seen:
            continue
        seen.add(version_id)
        version = await versions_repo.find_by_id(version_id)
        if version is None or version.workspace_id != workspace_id:
            raise ValueError("tool version is not available in this workspace")
        tool = await tools_repo.find_by_id(version.tool_id)
        if tool is None or tool.status != "active":
            raise ValueError("tool is not enabled")
        resolved.append((version.id, version.risk_level))
    return resolved


async def record_bindings(
    conn: AsyncConnection[Any],
    *,
    agent_version_id: str,
    tenant_id: str,
    workspace_id: str,
    bindings: list[tuple[str, str]],
) -> None:
    repo = BindingsRepository(conn)
    for tool_version_id, risk_level in bindings:
        await repo.add(
            agent_version_id=agent_version_id,
            tool_version_id=tool_version_id,
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            risk_level=risk_level,
        )
