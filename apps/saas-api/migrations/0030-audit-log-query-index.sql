-- Up Migration
-- 审计查询：平台管理员按 (created_at, id) 游标读取全量记录。

CREATE INDEX IF NOT EXISTS audit_logs_created_id_idx
  ON audit.audit_logs (created_at DESC, id DESC);

-- Down Migration

DROP INDEX IF EXISTS audit.audit_logs_created_id_idx;
