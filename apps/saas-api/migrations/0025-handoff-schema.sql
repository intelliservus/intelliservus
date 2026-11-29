-- Up Migration
-- 人工接管、工作时间与离线留言。

ALTER TABLE support.conversations
  ADD COLUMN handoff_status text NOT NULL DEFAULT 'none'
    CHECK (handoff_status IN ('none', 'pending', 'awaiting', 'human', 'closed'));

CREATE TABLE support.handoffs (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id         uuid NOT NULL,
  workspace_id      uuid NOT NULL,
  conversation_id   uuid NOT NULL REFERENCES support.conversations (id) ON DELETE CASCADE,
  reason            text NOT NULL,
  status            text NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'synced', 'failed')),
  summary           jsonb NOT NULL DEFAULT '{}'::jsonb,
  requested_by_type text NOT NULL DEFAULT 'system'
                    CHECK (requested_by_type IN ('system', 'user', 'customer')),
  requested_by      uuid,
  attempts          integer NOT NULL DEFAULT 0,
  last_error        text,
  created_at        timestamptz NOT NULL DEFAULT now(),
  synced_at         timestamptz
);
CREATE INDEX handoffs_conversation_idx
  ON support.handoffs (conversation_id, created_at DESC);
CREATE INDEX handoffs_pending_idx
  ON support.handoffs (tenant_id, created_at) WHERE status = 'pending';

CREATE TABLE support.offline_messages (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL,
  workspace_id    uuid NOT NULL,
  conversation_id uuid NOT NULL REFERENCES support.conversations (id) ON DELETE CASCADE,
  contact_id      uuid,
  content         text NOT NULL,
  contact_info    jsonb NOT NULL DEFAULT '{}'::jsonb,
  status          text NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending', 'claimed', 'closed')),
  claimed_by      uuid,
  created_at      timestamptz NOT NULL DEFAULT now(),
  claimed_at      timestamptz,
  closed_at       timestamptz,
  expires_at      timestamptz NOT NULL DEFAULT now() + interval '30 days'
);
CREATE INDEX offline_messages_queue_idx
  ON support.offline_messages (workspace_id, status, created_at);
CREATE INDEX offline_messages_expiry_idx ON support.offline_messages (expires_at);

CREATE TABLE tenant.workspace_handoff_settings (
  workspace_id       uuid PRIMARY KEY
                     REFERENCES tenant.workspaces (id) ON DELETE CASCADE,
  tenant_id          uuid NOT NULL,
  timezone           text NOT NULL DEFAULT 'UTC',
  weekly_hours       jsonb NOT NULL DEFAULT '{}'::jsonb,
  holidays           jsonb NOT NULL DEFAULT '[]'::jsonb,
  offline_message    text,
  expected_reply     text,
  manual_offline     boolean NOT NULL DEFAULT false,
  recovery_strategy  text NOT NULL DEFAULT 'stay_silent'
                     CHECK (recovery_strategy IN ('resume_ai', 'stay_silent')),
  chatwoot_team_id   text,
  chatwoot_assignee_id text,
  updated_at         timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE support.handoffs ENABLE ROW LEVEL SECURITY;
ALTER TABLE support.handoffs FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON support.handoffs
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

ALTER TABLE support.offline_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE support.offline_messages FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON support.offline_messages
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

ALTER TABLE tenant.workspace_handoff_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.workspace_handoff_settings FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tenant.workspace_handoff_settings
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

-- Down Migration

DROP TABLE IF EXISTS tenant.workspace_handoff_settings;
DROP TABLE IF EXISTS support.offline_messages;
DROP TABLE IF EXISTS support.handoffs;
ALTER TABLE support.conversations DROP COLUMN IF EXISTS handoff_status;
