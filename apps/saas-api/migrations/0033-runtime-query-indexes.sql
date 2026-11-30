-- Up Migration
-- 控制台查询端点：Run 与工具执行列表的排序列索引。

CREATE INDEX IF NOT EXISTS agent_runs_workspace_created_idx
  ON agent.agent_runs (workspace_id, created_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS tool_executions_version_created_idx
  ON tooling.tool_executions (tool_version_id, created_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS knowledge_base_versions_kb_idx
  ON knowledge.knowledge_base_versions (knowledge_base_id, version_no DESC);

-- Down Migration

DROP INDEX IF EXISTS knowledge.knowledge_base_versions_kb_idx;
DROP INDEX IF EXISTS tooling.tool_executions_version_created_idx;
DROP INDEX IF EXISTS agent.agent_runs_workspace_created_idx;
