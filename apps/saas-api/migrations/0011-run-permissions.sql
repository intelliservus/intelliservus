-- Up Migration
-- Run 只读权限点，并回填存量租户角色。

INSERT INTO iam.permissions (key, description) VALUES
  ('run:read', '查看 Agent Run 详情')
ON CONFLICT (key) DO NOTHING;

INSERT INTO iam.role_permissions (role_id, permission_key)
SELECT r.id, 'run:read'
  FROM iam.roles r
 WHERE r.name IN ('tenant_admin', 'agent')
ON CONFLICT DO NOTHING;

-- Down Migration

DELETE FROM iam.role_permissions WHERE permission_key = 'run:read';
DELETE FROM iam.permissions WHERE key = 'run:read';
