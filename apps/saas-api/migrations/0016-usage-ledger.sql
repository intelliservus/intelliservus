-- Up Migration
-- 模型用量与成本：追加写，供 0020 汇总。

CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE analytics.usage_ledger (
  id           bigserial PRIMARY KEY,
  tenant_id    uuid NOT NULL,
  workspace_id uuid NOT NULL,
  agent_id         uuid,
  agent_version_id uuid,
  conversation_id  uuid,
  agent_run_id     uuid,
  provider     text NOT NULL,
  model        text NOT NULL,
  usage_type   text NOT NULL
               CHECK (usage_type IN ('chat_input', 'chat_output', 'embedding')),
  quantity     bigint NOT NULL CHECK (quantity >= 0),
  unit_cost    numeric(18, 8) NOT NULL DEFAULT 0,
  amount       numeric(18, 6) NOT NULL DEFAULT 0,
  currency     text NOT NULL DEFAULT 'USD',
  latency_ms   integer,
  estimated    boolean NOT NULL DEFAULT true,
  occurred_at  timestamptz NOT NULL DEFAULT now(),
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX usage_ledger_tenant_idx
  ON analytics.usage_ledger (tenant_id, occurred_at DESC);
CREATE INDEX usage_ledger_run_idx ON analytics.usage_ledger (agent_run_id);

CREATE FUNCTION analytics.reject_mutation() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'usage_ledger is append-only';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER usage_ledger_no_update BEFORE UPDATE ON analytics.usage_ledger
  FOR EACH ROW EXECUTE FUNCTION analytics.reject_mutation();
CREATE TRIGGER usage_ledger_no_delete BEFORE DELETE ON analytics.usage_ledger
  FOR EACH ROW EXECUTE FUNCTION analytics.reject_mutation();

ALTER TABLE analytics.usage_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics.usage_ledger FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON analytics.usage_ledger
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

GRANT USAGE ON SCHEMA analytics TO saas_app;
GRANT SELECT, INSERT ON analytics.usage_ledger TO saas_app;
GRANT USAGE, SELECT ON SEQUENCE analytics.usage_ledger_id_seq TO saas_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA analytics
  GRANT SELECT, INSERT ON TABLES TO saas_app;

-- Down Migration

ALTER DEFAULT PRIVILEGES IN SCHEMA analytics
  REVOKE SELECT, INSERT ON TABLES FROM saas_app;
REVOKE USAGE, SELECT ON SEQUENCE analytics.usage_ledger_id_seq FROM saas_app;
REVOKE SELECT, INSERT ON analytics.usage_ledger FROM saas_app;
REVOKE USAGE ON SCHEMA analytics FROM saas_app;

DROP TABLE IF EXISTS analytics.usage_ledger;
DROP FUNCTION IF EXISTS analytics.reject_mutation();
DROP SCHEMA IF EXISTS analytics;
