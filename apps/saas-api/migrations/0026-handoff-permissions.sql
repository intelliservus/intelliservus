-- Up Migration
-- 人工协作权限点。

INSERT INTO iam.permissions (key, description) VALUES
  ('handoff:read',   '查看接管记录与离线留言'),
  ('handoff:manage', '触发接管、配置工作时间、认领离线留言')
ON CONFLICT (key) DO NOTHING;

INSERT INTO iam.role_permissions (role_id, permission_key)
SELECT r.id, p.key
  FROM iam.roles r
  JOIN iam.permissions p
    ON (r.name = 'tenant_admin' AND p.key IN ('handoff:read', 'handoff:manage'))
    OR (r.name = 'agent' AND p.key IN ('handoff:read', 'handoff:manage'))
ON CONFLICT DO NOTHING;

-- Down Migration

DELETE FROM iam.role_permissions
 WHERE permission_key IN ('handoff:read', 'handoff:manage');

DELETE FROM iam.permissions
 WHERE key IN ('handoff:read', 'handoff:manage');
