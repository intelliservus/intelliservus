from __future__ import annotations

from psycopg import AsyncConnection
from psycopg.rows import dict_row

from ..support_adapter.mapping import ChannelMapping, MappingResult, Unresolved


class SqlMappingResolver:
    """只从映射表解析，绝不使用 payload 里的租户字段。

    带 inbox 的事件必须精确命中渠道；只带 account 的元数据事件允许解析到
    workspace 而不带 channel（事件标准化后不会创建消息）。
    """

    async def resolve(
        self,
        conn: AsyncConnection[object],
        *,
        provider: str,
        account_id: str,
        inbox_id: str | None,
    ) -> MappingResult:
        if inbox_id is not None:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT m.tenant_id, m.workspace_id, c.id AS channel_id,
                           c.default_agent_id
                      FROM support.chatwoot_mappings m
                      JOIN support.channels c
                        ON c.workspace_id = m.workspace_id
                       AND c.inbox_id = %s
                     WHERE m.account_id = %s
                       AND m.status = 'active'
                    """,
                    [str(inbox_id), str(account_id)],
                )
                row = await cur.fetchone()
            if row is None:
                return Unresolved("inbox_not_mapped")
            return ChannelMapping(
                tenant_id=str(row["tenant_id"]),
                workspace_id=str(row["workspace_id"]),
                channel_id=str(row["channel_id"]),
                default_agent_id=(
                    None
                    if row["default_agent_id"] is None
                    else str(row["default_agent_id"])
                ),
            )

        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT tenant_id, workspace_id
                  FROM support.chatwoot_mappings
                 WHERE account_id = %s AND status = 'active'
                """,
                [str(account_id)],
            )
            row = await cur.fetchone()
        if row is None:
            return Unresolved("account_not_mapped")
        return ChannelMapping(
            tenant_id=str(row["tenant_id"]),
            workspace_id=str(row["workspace_id"]),
            channel_id=None,
        )
