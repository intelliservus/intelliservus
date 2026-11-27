-- Up Migration
-- 渠道权限点，并回填存量租户角色（只改常量会让现有租户立刻 403）。

INSERT INTO iam.permissions (key, description) VALUES
  ('channel:read',   '查看渠道与 Chatwoot 映射'),
  ('channel:manage', '管理渠道与 Chatwoot Account 开通')
ON CONFLICT (key) DO NOTHING;

INSERT INTO iam.role_permissions (role_id, permission_key)
SELECT r.id, p.key
  FROM iam.roles r
  JOIN iam.permissions p
    ON (r.name = 'tenant_admin' AND p.key IN ('channel:read', 'channel:manage'))
    OR (r.name = 'agent' AND p.key = 'channel:read')
ON CONFLICT DO NOTHING;

-- Down Migration

DELETE FROM iam.role_permissions
 WHERE permission_key IN ('channel:read', 'channel:manage');

DELETE FROM iam.permissions
 WHERE key IN ('channel:read', 'channel:manage');
