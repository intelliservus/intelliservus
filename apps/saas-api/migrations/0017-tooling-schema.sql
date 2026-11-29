-- Up Migration
-- 工具执行：工具、不可变版本、凭证、Agent 绑定、执行记录与出站审计。

CREATE SCHEMA IF NOT EXISTS tooling;

CREATE TABLE tooling.tools (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id    uuid NOT NULL,
  workspace_id uuid NOT NULL,
  name         text NOT NULL,
  description  text,
  status       text NOT NULL DEFAULT 'active'
               CHECK (status IN ('active', 'disabled', 'archived')),
  created_by   uuid,
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (workspace_id, name)
);
CREATE INDEX tools_workspace_idx ON tooling.tools (workspace_id, status);

CREATE TABLE tooling.tool_versions (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tool_id            uuid NOT NULL REFERENCES tooling.tools (id) ON DELETE CASCADE,
  tenant_id          uuid NOT NULL,
  workspace_id       uuid NOT NULL,
  version_no         integer NOT NULL,
  method             text NOT NULL
                     CHECK (method IN ('GET', 'POST', 'PUT', 'PATCH', 'DELETE')),
  url_template       text NOT NULL,
  request_schema     jsonb NOT NULL,
  response_schema    jsonb NOT NULL,
  response_fields    text[] NOT NULL DEFAULT '{}',
  risk_level         text NOT NULL CHECK (risk_level IN ('R0', 'R1', 'R2', 'R3')),
  identity_level     text CHECK (identity_level IN ('T0', 'T1', 'T2', 'T3')),
  ownership_required boolean NOT NULL DEFAULT false,
  timeout_ms         integer NOT NULL DEFAULT 15000
                     CHECK (timeout_ms BETWEEN 100 AND 60000),
  retry_policy       jsonb NOT NULL DEFAULT '{"max_attempts": 1}'::jsonb,
  checksum           text NOT NULL,
  created_by         uuid,
  created_at         timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tool_id, version_no)
);
CREATE INDEX tool_versions_tool_idx ON tooling.tool_versions (tool_id, version_no DESC);

CREATE TABLE tooling.tool_credentials (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tool_id       uuid NOT NULL REFERENCES tooling.tools (id) ON DELETE CASCADE,
  tenant_id     uuid NOT NULL,
  workspace_id  uuid NOT NULL,
  ciphertext    bytea NOT NULL,
  mask          text NOT NULL,
  header_name   text NOT NULL DEFAULT 'Authorization',
  header_prefix text NOT NULL DEFAULT 'Bearer ',
  allowed_host  text NOT NULL,
  status        text NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'rotating', 'revoked')),
  rotated_from  uuid REFERENCES tooling.tool_credentials (id),
  last_used_at  timestamptz,
  revoked_at    timestamptz,
  created_by    uuid,
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX tool_credentials_active_idx
  ON tooling.tool_credentials (tool_id) WHERE status = 'active';
CREATE INDEX tool_credentials_rotating_idx
  ON tooling.tool_credentials (tool_id) WHERE status = 'rotating';

CREATE TABLE tooling.agent_tool_bindings (
  agent_version_id uuid NOT NULL,
  tool_version_id  uuid NOT NULL
                   REFERENCES tooling.tool_versions (id) ON DELETE RESTRICT,
  tenant_id        uuid NOT NULL,
  workspace_id     uuid NOT NULL,
  risk_level       text NOT NULL CHECK (risk_level IN ('R0', 'R1', 'R2', 'R3')),
  created_at       timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (agent_version_id, tool_version_id)
);
CREATE INDEX agent_tool_bindings_version_idx
  ON tooling.agent_tool_bindings (agent_version_id);

CREATE TABLE tooling.tool_executions (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL,
  workspace_id    uuid NOT NULL,
  agent_run_id    uuid,
  conversation_id uuid,
  tool_version_id uuid NOT NULL REFERENCES tooling.tool_versions (id),
  idempotency_key text NOT NULL,
  state           text NOT NULL CHECK (state IN (
                    'REQUESTED', 'VALIDATING', 'NEEDS_CONFIRMATION', 'AUTHORIZED',
                    'EXECUTING', 'SUCCEEDED', 'FAILED', 'DENIED',
                    'TIMEOUT_UNKNOWN', 'CANCELLED', 'MOCKED')),
  step            integer CHECK (step BETWEEN 1 AND 10),
  deny_code       text,
  input_summary   jsonb NOT NULL DEFAULT '{}'::jsonb,
  output_summary  jsonb NOT NULL DEFAULT '{}'::jsonb,
  latency_ms      integer,
  response_bytes  integer,
  trace_id        text,
  is_test         boolean NOT NULL DEFAULT false,
  review_status   text NOT NULL DEFAULT 'none' CHECK (review_status IN (
                    'none', 'pending', 'confirmed_executed',
                    'confirmed_not_executed', 'inconclusive')),
  review_note     text,
  created_at      timestamptz NOT NULL DEFAULT now(),
  finished_at     timestamptz,
  UNIQUE (tool_version_id, idempotency_key)
);
CREATE INDEX tool_executions_run_idx ON tooling.tool_executions (agent_run_id);
CREATE INDEX tool_executions_tenant_idx
  ON tooling.tool_executions (tenant_id, created_at DESC);
CREATE INDEX tool_executions_review_idx
  ON tooling.tool_executions (review_status) WHERE review_status = 'pending';

-- Run 记录工具调用摘要，供 GET /agent-runs/{id} 直接返回。
ALTER TABLE agent.agent_runs
  ADD COLUMN tool_calls jsonb NOT NULL DEFAULT '[]'::jsonb;

-- 版本快照不可变：任何更新或删除都拒绝。
CREATE FUNCTION tooling.reject_row_mutation() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'row is immutable';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tool_versions_no_update BEFORE UPDATE ON tooling.tool_versions
  FOR EACH ROW EXECUTE FUNCTION tooling.reject_row_mutation();
CREATE TRIGGER tool_versions_no_delete BEFORE DELETE ON tooling.tool_versions
  FOR EACH ROW EXECUTE FUNCTION tooling.reject_row_mutation();

-- 出站审计：追加写，记录每次尝试的判定与解析地址。
CREATE TABLE audit.outbound_request_audits (
  id             bigserial PRIMARY KEY,
  tenant_id      uuid NOT NULL,
  workspace_id   uuid,
  agent_run_id   uuid,
  execution_id   uuid,
  module         text NOT NULL,
  url_masked     text NOT NULL,
  resolved_ips   text[] NOT NULL DEFAULT '{}',
  redirect_chain jsonb NOT NULL DEFAULT '[]'::jsonb,
  decision       text NOT NULL CHECK (decision IN ('allowed', 'blocked')),
  status         text,
  latency_ms     integer,
  block_reason   text,
  created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX outbound_request_audits_tenant_idx
  ON audit.outbound_request_audits (tenant_id, created_at DESC);

CREATE TRIGGER outbound_request_audits_no_update
  BEFORE UPDATE ON audit.outbound_request_audits
  FOR EACH ROW EXECUTE FUNCTION audit.reject_mutation();
CREATE TRIGGER outbound_request_audits_no_delete
  BEFORE DELETE ON audit.outbound_request_audits
  FOR EACH ROW EXECUTE FUNCTION audit.reject_mutation();

-- RLS：所有新表按租户隔离。
DO $$
DECLARE
  t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'tools', 'tool_versions', 'tool_credentials',
    'agent_tool_bindings', 'tool_executions'
  ] LOOP
    EXECUTE format('ALTER TABLE tooling.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE tooling.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format(
      'CREATE POLICY tenant_isolation ON tooling.%I
         FOR ALL
         USING (
           current_setting(''app.scope'', true) = ''platform''
           OR tenant_id = NULLIF(current_setting(''app.tenant_id'', true), '''')::uuid
         )
         WITH CHECK (
           current_setting(''app.scope'', true) = ''platform''
           OR tenant_id = NULLIF(current_setting(''app.tenant_id'', true), '''')::uuid
         )', t);
  END LOOP;
END
$$;

ALTER TABLE audit.outbound_request_audits ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit.outbound_request_audits FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON audit.outbound_request_audits
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

GRANT USAGE ON SCHEMA tooling TO saas_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA tooling TO saas_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA tooling
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO saas_app;

GRANT SELECT, INSERT ON audit.outbound_request_audits TO saas_app;
GRANT USAGE, SELECT ON SEQUENCE audit.outbound_request_audits_id_seq TO saas_app;

-- Down Migration

REVOKE USAGE, SELECT ON SEQUENCE audit.outbound_request_audits_id_seq FROM saas_app;
REVOKE SELECT, INSERT ON audit.outbound_request_audits FROM saas_app;

ALTER DEFAULT PRIVILEGES IN SCHEMA tooling
  REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM saas_app;
REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA tooling FROM saas_app;
REVOKE USAGE ON SCHEMA tooling FROM saas_app;

DROP TABLE IF EXISTS audit.outbound_request_audits;
ALTER TABLE agent.agent_runs DROP COLUMN IF EXISTS tool_calls;
DROP TRIGGER IF EXISTS tool_versions_no_update ON tooling.tool_versions;
DROP TRIGGER IF EXISTS tool_versions_no_delete ON tooling.tool_versions;
DROP FUNCTION IF EXISTS tooling.reject_row_mutation();
DROP TABLE IF EXISTS tooling.tool_executions;
DROP TABLE IF EXISTS tooling.agent_tool_bindings;
DROP TABLE IF EXISTS tooling.tool_credentials;
DROP TABLE IF EXISTS tooling.tool_versions;
DROP TABLE IF EXISTS tooling.tools;
DROP SCHEMA IF EXISTS tooling;
