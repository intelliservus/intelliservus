-- Up Migration
-- 平台级模型供应商与模型配置。凭证以信封加密保存，API 只返回掩码。

CREATE SCHEMA IF NOT EXISTS model;

CREATE TABLE model.providers (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name                text NOT NULL UNIQUE,
  kind                text NOT NULL CHECK (kind IN ('anthropic', 'openai')),
  base_url            text NOT NULL,
  api_key_ciphertext  bytea,
  api_key_mask        text,
  status              text NOT NULL DEFAULT 'active'
                      CHECK (status IN ('active', 'disabled')),
  created_by          uuid,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE model.configs (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name          text NOT NULL UNIQUE,
  provider_id   uuid NOT NULL REFERENCES model.providers (id),
  model_name    text NOT NULL,
  temperature   numeric(3, 2) NOT NULL DEFAULT 0.2
                CHECK (temperature >= 0 AND temperature <= 2),
  max_tokens    integer NOT NULL DEFAULT 1024
                CHECK (max_tokens > 0 AND max_tokens <= 200000),
  status        text NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'disabled')),
  created_by    uuid,
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX model_configs_provider_idx ON model.configs (provider_id);

GRANT USAGE ON SCHEMA model TO saas_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA model TO saas_app;

-- Down Migration

REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA model FROM saas_app;
REVOKE USAGE ON SCHEMA model FROM saas_app;
DROP TABLE IF EXISTS model.configs;
DROP TABLE IF EXISTS model.providers;
DROP SCHEMA IF EXISTS model;
