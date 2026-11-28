-- Up Migration
-- A0 影子模式运行记录：一条入站消息对同一 Agent 版本只执行一次。

CREATE TABLE agent.agent_runs (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL,
  workspace_id        uuid NOT NULL,
  conversation_id     uuid NOT NULL,
  channel_id          uuid,
  input_message_id    uuid NOT NULL,
  agent_id            uuid NOT NULL,
  agent_version_id    uuid NOT NULL REFERENCES agent.agent_versions (id),
  state               text NOT NULL DEFAULT 'queued'
                      CHECK (state IN (
                        'queued', 'running', 'succeeded', 'failed',
                        'cancelled', 'superseded'
                      )),
  output_draft        text,
  error_code          text,
  model               text,
  input_tokens        integer,
  output_tokens       integer,
  trace_id            text NOT NULL DEFAULT '',
  context_truncated   boolean NOT NULL DEFAULT false,
  truncated_messages  integer NOT NULL DEFAULT 0,
  started_at          timestamptz,
  finished_at         timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  UNIQUE (input_message_id, agent_version_id)
);
CREATE INDEX agent_runs_conversation_idx
  ON agent.agent_runs (conversation_id, created_at DESC);

ALTER TABLE agent.agent_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent.agent_runs FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON agent.agent_runs
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA agent TO saas_app;

-- Down Migration

REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA agent FROM saas_app;
DROP TABLE IF EXISTS agent.agent_runs;
