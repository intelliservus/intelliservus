-- Up Migration
-- 统一出站：审计记录增加目标档位与规范化主机。

ALTER TABLE audit.outbound_request_audits
  ADD COLUMN profile text NOT NULL DEFAULT 'tenant'
    CHECK (profile IN ('tenant', 'platform')),
  ADD COLUMN target_host text;

CREATE INDEX outbound_request_audits_profile_idx
  ON audit.outbound_request_audits (profile, created_at DESC);

-- Down Migration

DROP INDEX IF EXISTS audit.outbound_request_audits_profile_idx;
ALTER TABLE audit.outbound_request_audits
  DROP COLUMN IF EXISTS target_host,
  DROP COLUMN IF EXISTS profile;
