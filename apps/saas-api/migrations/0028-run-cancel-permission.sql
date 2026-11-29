-- Up Migration
-- Run 取消权限点。

INSERT INTO iam.permissions (key, description) VALUES
  ('run:cancel', '取消运行中的 Agent Run')
ON CONFLICT (key) DO NOTHING;

INSERT INTO iam.role_permissions (role_id, permission_key)
SELECT r.id, p.key
  FROM iam.roles r
  JOIN iam.permissions p ON p.key = 'run:cancel'
 WHERE r.name IN ('tenant_admin', 'agent')
ON CONFLICT DO NOTHING;

-- Down Migration

DELETE FROM iam.role_permissions WHERE permission_key = 'run:cancel';
DELETE FROM iam.permissions WHERE key = 'run:cancel';
