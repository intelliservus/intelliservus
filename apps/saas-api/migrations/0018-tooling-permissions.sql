-- Up Migration
-- 工具权限点，并回填存量租户角色。

INSERT INTO iam.permissions (key, description) VALUES
  ('tool:read',   '查看工具、版本与执行记录'),
  ('tool:manage', '创建工具与版本、管理凭证、执行测试')
ON CONFLICT (key) DO NOTHING;

INSERT INTO iam.role_permissions (role_id, permission_key)
SELECT r.id, p.key
  FROM iam.roles r
  JOIN iam.permissions p
    ON (r.name = 'tenant_admin' AND p.key IN ('tool:read', 'tool:manage'))
    OR (r.name = 'agent' AND p.key = 'tool:read')
ON CONFLICT DO NOTHING;

-- Down Migration

DELETE FROM iam.role_permissions
 WHERE permission_key IN ('tool:read', 'tool:manage');

DELETE FROM iam.permissions
 WHERE key IN ('tool:read', 'tool:manage');
