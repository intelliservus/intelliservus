-- Up Migration
-- 渠道映射：Workspace ↔ Chatwoot Account / Inbox，以及账号开通状态与信封加密的密钥。

CREATE TABLE support.chatwoot_mappings (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id         uuid NOT NULL,
  -- 一个 Workspace 最多绑定一个 Account。
  workspace_id      uuid NOT NULL UNIQUE,
  -- 上游 Account ID；开通完成前为空，多个 NULL 允许（UNIQUE 默认不约束 NULL）。
  account_id        text UNIQUE,
  status            text NOT NULL DEFAULT 'provisioning'
                    CHECK (status IN (
                      'provisioning', 'active', 'sync_failed', 'unavailable', 'disabled'
                    )),
  provisioning_step text NOT NULL DEFAULT 'account'
                    CHECK (provisioning_step IN (
                      'account', 'user', 'account_user', 'inbox', 'webhook', 'done'
                    )),
  failed_step       text,
  -- 逐步开通的外部 ID（user/inbox/webhook），支撑断点重入。
  provisioning_state jsonb NOT NULL DEFAULT '{}'::jsonb,
  last_error        text,
  next_retry_at     timestamptz,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX chatwoot_mappings_retry_idx
  ON support.chatwoot_mappings (status, next_retry_at);

CREATE TABLE support.channels (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id        uuid NOT NULL,
  workspace_id     uuid NOT NULL,
  inbox_id         text NOT NULL,
  display_name     text,
  status           text NOT NULL DEFAULT 'active'
                   CHECK (status IN ('active', 'disabled')),
  -- 0006 建立 Agent 后再加外键与绑定接口。
  default_agent_id uuid,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  UNIQUE (workspace_id, inbox_id)
);
CREATE INDEX channels_workspace_idx ON support.channels (workspace_id);

-- 密钥按 (scope, ref_key) 存密文：Webhook 到达时尚未解析租户，故不设 tenant_id。
CREATE TABLE integration.secrets (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  scope               text NOT NULL,
  ref_key             text NOT NULL,
  ciphertext          bytea NOT NULL,
  previous_ciphertext bytea,
  key_version         integer NOT NULL DEFAULT 1,
  rotated_at          timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  UNIQUE (scope, ref_key)
);

ALTER TABLE support.chatwoot_mappings ENABLE ROW LEVEL SECURITY;
ALTER TABLE support.chatwoot_mappings FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON support.chatwoot_mappings
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

ALTER TABLE support.channels ENABLE ROW LEVEL SECURITY;
ALTER TABLE support.channels FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON support.channels
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA integration, support TO saas_app;

-- Down Migration

REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA integration, support FROM saas_app;

DROP TABLE IF EXISTS integration.secrets;
DROP TABLE IF EXISTS support.channels;
DROP TABLE IF EXISTS support.chatwoot_mappings;
