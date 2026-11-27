-- Up Migration
-- Agent 配置：可编辑草稿 + 不可变版本快照；版本指针用于发布与回滚。

CREATE SCHEMA IF NOT EXISTS agent;

CREATE TABLE agent.agents (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id         uuid NOT NULL,
  workspace_id      uuid NOT NULL,
  name              text NOT NULL,
  status            text NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'archived')),
  -- 可编辑草稿；创建版本时冻结为快照。
  draft_snapshot    jsonb NOT NULL DEFAULT '{}'::jsonb,
  active_version_id uuid,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  UNIQUE (workspace_id, name)
);
CREATE INDEX agents_workspace_idx ON agent.agents (workspace_id);

CREATE TABLE agent.agent_versions (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  agent_id      uuid NOT NULL REFERENCES agent.agents (id),
  tenant_id     uuid NOT NULL,
  workspace_id  uuid NOT NULL,
  version_no    integer NOT NULL,
  snapshot_json jsonb NOT NULL,
  checksum      text NOT NULL,
  created_by    uuid,
  created_at    timestamptz NOT NULL DEFAULT now(),
  UNIQUE (agent_id, version_no)
);
CREATE INDEX agent_versions_agent_idx ON agent.agent_versions (agent_id, version_no DESC);

-- 循环引用：生效版本指向版本表，故在建表后补外键。
ALTER TABLE agent.agents
  ADD CONSTRAINT agents_active_version_fk
  FOREIGN KEY (active_version_id) REFERENCES agent.agent_versions (id);

-- 版本不可变：任何更新或删除都直接失败（AC-AGENT-01）。
CREATE FUNCTION agent.reject_version_mutation() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'agent_versions is immutable';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER agent_versions_no_update BEFORE UPDATE ON agent.agent_versions
  FOR EACH ROW EXECUTE FUNCTION agent.reject_version_mutation();
CREATE TRIGGER agent_versions_no_delete BEFORE DELETE ON agent.agent_versions
  FOR EACH ROW EXECUTE FUNCTION agent.reject_version_mutation();

ALTER TABLE agent.agents ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent.agents FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON agent.agents
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

ALTER TABLE agent.agent_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent.agent_versions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON agent.agent_versions
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

-- 0005 预留的渠道绑定列补外键；Agent 不提供删除，SET NULL 仅作保险。
ALTER TABLE support.channels
  ADD CONSTRAINT channels_default_agent_fk
  FOREIGN KEY (default_agent_id) REFERENCES agent.agents (id) ON DELETE SET NULL;

GRANT USAGE ON SCHEMA agent TO saas_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA agent TO saas_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA agent
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO saas_app;

-- Down Migration

ALTER TABLE support.channels DROP CONSTRAINT IF EXISTS channels_default_agent_fk;

ALTER DEFAULT PRIVILEGES IN SCHEMA agent
  REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM saas_app;
REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA agent FROM saas_app;
REVOKE USAGE ON SCHEMA agent FROM saas_app;

DROP TRIGGER IF EXISTS agent_versions_no_delete ON agent.agent_versions;
DROP TRIGGER IF EXISTS agent_versions_no_update ON agent.agent_versions;
DROP FUNCTION IF EXISTS agent.reject_version_mutation();

ALTER TABLE agent.agents DROP CONSTRAINT IF EXISTS agents_active_version_fk;
DROP TABLE IF EXISTS agent.agent_versions;
DROP TABLE IF EXISTS agent.agents;
DROP SCHEMA IF EXISTS agent;
