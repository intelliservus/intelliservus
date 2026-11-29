-- Up Migration
-- 客户身份：渠道联系人、业务身份、绑定、短期凭证、验证记录与企业信任配置。

CREATE TABLE support.support_contacts (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL,
  workspace_id        uuid NOT NULL,
  channel_id          uuid NOT NULL REFERENCES support.channels (id) ON DELETE CASCADE,
  external_contact_id text NOT NULL,
  display_name        text,
  identifiers         jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  UNIQUE (channel_id, external_contact_id)
);
CREATE INDEX support_contacts_workspace_idx
  ON support.support_contacts (workspace_id, created_at DESC);

ALTER TABLE support.conversations
  ADD COLUMN contact_id uuid REFERENCES support.support_contacts (id) ON DELETE SET NULL;
CREATE INDEX conversations_contact_idx ON support.conversations (contact_id);

CREATE SCHEMA IF NOT EXISTS identity;

CREATE TABLE identity.customer_identities (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id    uuid NOT NULL,
  workspace_id uuid NOT NULL,
  customer_id  text NOT NULL,
  trust_level  text NOT NULL DEFAULT 'T0'
               CHECK (trust_level IN ('T0', 'T1', 'T2', 'T3')),
  status       text NOT NULL DEFAULT 'active'
               CHECK (status IN ('active', 'expired', 'revoked')),
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, workspace_id, customer_id)
);
CREATE INDEX customer_identities_workspace_idx
  ON identity.customer_identities (workspace_id);

CREATE TABLE identity.identity_credentials (
  jti          text PRIMARY KEY,
  tenant_id    uuid NOT NULL,
  workspace_id uuid NOT NULL,
  customer_id  text NOT NULL,
  issuer       text NOT NULL,
  audience     text NOT NULL,
  scope        text NOT NULL DEFAULT '',
  auth_level   text NOT NULL CHECK (auth_level IN ('t1', 't2')),
  resources    jsonb NOT NULL DEFAULT '[]'::jsonb,
  issued_at    timestamptz NOT NULL,
  expires_at   timestamptz NOT NULL,
  revoked_at   timestamptz,
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX identity_credentials_scope_idx
  ON identity.identity_credentials (tenant_id, workspace_id, customer_id, expires_at DESC);

CREATE TABLE identity.contact_identity_links (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL,
  workspace_id        uuid NOT NULL,
  contact_id          uuid NOT NULL
                      REFERENCES support.support_contacts (id) ON DELETE CASCADE,
  customer_identity_id uuid NOT NULL
                      REFERENCES identity.customer_identities (id) ON DELETE CASCADE,
  source              text NOT NULL
                      CHECK (source IN ('widget_hmac', 'enterprise_sso', 'otp')),
  credential_jti      text REFERENCES identity.identity_credentials (jti),
  verified_at         timestamptz NOT NULL DEFAULT now(),
  expires_at          timestamptz NOT NULL,
  status              text NOT NULL DEFAULT 'active'
                      CHECK (status IN ('active', 'expired', 'revoked')),
  UNIQUE (contact_id, customer_identity_id)
);
CREATE INDEX contact_identity_links_contact_idx
  ON identity.contact_identity_links (contact_id, status);
CREATE INDEX contact_identity_links_scope_idx
  ON identity.contact_identity_links (tenant_id, workspace_id, customer_identity_id);

CREATE TABLE identity.verifications (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id    uuid NOT NULL,
  workspace_id uuid NOT NULL,
  kind         text NOT NULL,
  nonce        text NOT NULL,
  subject      text,
  created_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, kind, nonce)
);
CREATE INDEX verifications_created_idx ON identity.verifications (created_at);

CREATE TABLE identity.trust_configs (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id    uuid NOT NULL,
  workspace_id uuid NOT NULL,
  issuer       text NOT NULL,
  jwks_url     text NOT NULL,
  algorithms   text[] NOT NULL DEFAULT ARRAY['ES256']::text[],
  status       text NOT NULL DEFAULT 'active'
               CHECK (status IN ('active', 'disabled')),
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (workspace_id, issuer)
);
CREATE INDEX trust_configs_workspace_idx
  ON identity.trust_configs (workspace_id) WHERE status = 'active';

ALTER TABLE tooling.tool_versions ADD COLUMN resource_param text;

DO $$
DECLARE
  t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['support_contacts'] LOOP
    EXECUTE format('ALTER TABLE support.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE support.%I FORCE ROW LEVEL SECURITY', t);
  END LOOP;
  FOREACH t IN ARRAY ARRAY[
    'customer_identities', 'identity_credentials', 'contact_identity_links',
    'verifications', 'trust_configs'
  ] LOOP
    EXECUTE format('ALTER TABLE identity.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE identity.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format(
      'CREATE POLICY tenant_isolation ON identity.%I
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

-- support_contacts 的策略随 support schema 既有写法单独建立（避免循环内跨 schema 模板）。
DROP POLICY IF EXISTS tenant_isolation ON support.support_contacts;
CREATE POLICY tenant_isolation ON support.support_contacts
  FOR ALL
  USING (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  )
  WITH CHECK (
    current_setting('app.scope', true) = 'platform'
    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  );

GRANT USAGE ON SCHEMA identity TO saas_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA identity TO saas_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA identity
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO saas_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON support.support_contacts TO saas_app;

-- Down Migration

REVOKE SELECT, INSERT, UPDATE, DELETE ON support.support_contacts FROM saas_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA identity
  REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM saas_app;
REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA identity FROM saas_app;
REVOKE USAGE ON SCHEMA identity FROM saas_app;

DROP TABLE IF EXISTS identity.trust_configs;
DROP TABLE IF EXISTS identity.verifications;
DROP TABLE IF EXISTS identity.contact_identity_links;
DROP TABLE IF EXISTS identity.identity_credentials;
DROP TABLE IF EXISTS identity.customer_identities;
DROP SCHEMA IF EXISTS identity;

ALTER TABLE tooling.tool_versions DROP COLUMN IF EXISTS resource_param;

DROP INDEX IF EXISTS support.conversations_contact_idx;
ALTER TABLE support.conversations DROP COLUMN IF EXISTS contact_id;
DROP TABLE IF EXISTS support.support_contacts;
