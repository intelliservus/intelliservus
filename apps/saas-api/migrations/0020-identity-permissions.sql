-- Up Migration
-- 客户身份权限点，并回填存量租户角色。

INSERT INTO iam.permissions (key, description) VALUES
  ('identity:read',   '查看客户身份、绑定与匿名化等级'),
  ('identity:manage', '管理身份配置、联系人链接与吊销')
ON CONFLICT (key) DO NOTHING;

INSERT INTO iam.role_permissions (role_id, permission_key)
SELECT r.id, p.key
  FROM iam.roles r
  JOIN iam.permissions p
    ON (r.name = 'tenant_admin' AND p.key IN ('identity:read', 'identity:manage'))
    OR (r.name = 'agent' AND p.key = 'identity:read')
ON CONFLICT DO NOTHING;

-- Down Migration

DELETE FROM iam.role_permissions
 WHERE permission_key IN ('identity:read', 'identity:manage');

DELETE FROM iam.permissions
 WHERE key IN ('identity:read', 'identity:manage');
