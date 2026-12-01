-- Up Migration
-- 主管待办中心：按工作空间与状态列出待确认草稿。

CREATE INDEX IF NOT EXISTS reply_drafts_workspace_state_idx
  ON agent.reply_drafts (workspace_id, state, created_at DESC, id DESC);

-- Down Migration

DROP INDEX IF EXISTS agent.reply_drafts_workspace_state_idx;
