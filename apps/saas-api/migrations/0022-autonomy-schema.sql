-- Up Migration
-- A1/A2 自治：会话状态、草稿、工具审批与 T3 二次认证。

ALTER TABLE support.conversations
  ADD COLUMN ai_status text NOT NULL DEFAULT 'ai_replied'
    CHECK (ai_status IN (
      'ai_processing', 'ai_replied', 'awaiting_customer', 'pending_handoff',
      'awaiting_human', 'human_processing', 'human_closed', 'resolved',
      'closed', 'error'
    )),
  ADD COLUMN state_version bigint NOT NULL DEFAULT 0,
  ADD COLUMN ai_draft_state text NOT NULL DEFAULT 'none'
    CHECK (ai_draft_state IN ('none', 'pending'));

ALTER TABLE support.messages
  ADD COLUMN sender_type text,
  ADD COLUMN is_ai boolean NOT NULL DEFAULT false;

CREATE TABLE agent.reply_drafts (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id        uuid NOT NULL,
  workspace_id     uuid NOT NULL,
  conversation_id  uuid NOT NULL REFERENCES support.conversations (id) ON DELETE CASCADE,
  agent_run_id     uuid NOT NULL REFERENCES agent.agent_runs (id) ON DELETE CASCADE,
  content          text NOT NULL,
  confirmed_content text,
  state            text NOT NULL DEFAULT 'pending'
                   CHECK (state IN (
                     'pending', 'sending', 'sent', 'rejected',
                     'expired', 'adopted_manually', 'failed'
                   )),
  source_autonomy  text NOT NULL CHECK (source_autonomy IN ('A1', 'A2')),
  note_external_id text,
  decided_by       uuid,
  decided_at       timestamptz,
  reason           text,
  created_at       timestamptz NOT NULL DEFAULT now(),
  expires_at       timestamptz NOT NULL,
  sent_at          timestamptz,
  updated_at       timestamptz NOT NULL DEFAULT now(),
  UNIQUE (agent_run_id)
);
CREATE INDEX reply_drafts_pending_idx
  ON agent.reply_drafts (conversation_id, created_at DESC)
  WHERE state = 'pending';
CREATE INDEX reply_drafts_tenant_idx
  ON agent.reply_drafts (tenant_id, created_at DESC);

CREATE TABLE tooling.tool_approvals (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  execution_id  uuid NOT NULL UNIQUE
                REFERENCES tooling.tool_executions (id) ON DELETE CASCADE,
  tenant_id     uuid NOT NULL,
  workspace_id  uuid NOT NULL,
  risk_level    text NOT NULL CHECK (risk_level IN ('R0', 'R1', 'R2', 'R3')),
  state         text NOT NULL DEFAULT 'pending'
                CHECK (state IN ('pending', 'approved', 'rejected', 'expired')),
  requested_by  text,
  requested_at  timestamptz NOT NULL DEFAULT now(),
  expires_at    timestamptz NOT NULL,
  decided_by    uuid,
  decided_at    timestamptz,
  note          text
);
CREATE INDEX tool_approvals_pending_idx
  ON tooling.tool_approvals (tenant_id, requested_at) WHERE state = 'pending';

CREATE TABLE identity.t3_challenges (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id            uuid NOT NULL,
  workspace_id         uuid NOT NULL,
  conversation_id      uuid,
  contact_id           uuid NOT NULL,
  customer_identity_id uuid NOT NULL
                       REFERENCES identity.customer_identities (id) ON DELETE CASCADE,
  code_hash            text NOT NULL,
  salt                 text NOT NULL,
  attempts             integer NOT NULL DEFAULT 0,
  max_attempts         integer NOT NULL DEFAULT 3,
  expires_at           timestamptz NOT NULL,
  consumed_at          timestamptz,
  created_at           timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX t3_challenges_scope_idx
  ON identity.t3_challenges (tenant_id, workspace_id, contact_id, created_at DESC);

CREATE TABLE identity.t3_grants (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id            uuid NOT NULL,
  workspace_id         uuid NOT NULL,
  contact_id           uuid NOT NULL,
  customer_identity_id uuid NOT NULL
                       REFERENCES identity.customer_identities (id) ON DELETE CASCADE,
  expires_at           timestamptz NOT NULL,
  created_at           timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX t3_grants_active_idx
  ON identity.t3_grants (contact_id, expires_at);

ALTER TABLE agent.reply_drafts ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent.reply_drafts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON agent.reply_drafts
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

ALTER TABLE tooling.tool_approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE tooling.tool_approvals FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tooling.tool_approvals
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

ALTER TABLE identity.t3_challenges ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.t3_challenges FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON identity.t3_challenges
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

ALTER TABLE identity.t3_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.t3_grants FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON identity.t3_grants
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

DROP TABLE IF EXISTS identity.t3_grants;
DROP TABLE IF EXISTS identity.t3_challenges;
DROP TABLE IF EXISTS tooling.tool_approvals;
DROP TABLE IF EXISTS agent.reply_drafts;

ALTER TABLE support.messages
  DROP COLUMN IF EXISTS is_ai,
  DROP COLUMN IF EXISTS sender_type;

ALTER TABLE support.conversations
  DROP COLUMN IF EXISTS ai_draft_state,
  DROP COLUMN IF EXISTS state_version,
  DROP COLUMN IF EXISTS ai_status;
